"""One bounded, synchronous graph invocation per explicit user event."""
import hashlib
import time
from uuid import UUID, uuid4

from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context

from app.ai.providers.router import ProviderUnavailable
from app.core.errors import AppError
from app.orchestration.state import (
    WorkflowCommand, WorkflowConfirm, WorkflowDocument, WorkflowEscalate, WorkflowImage,
    WorkflowInterrupt, WorkflowRecord, WorkflowResult, WorkflowResume, WorkflowSpeech, WorkflowState,
    WorkflowText, WorkflowTranscribe,
)
from app.schemas.tasks import Profile


class WorkflowService:
    def __init__(self, tasks, intelligence, speech, images, documents, observability, *,
                 clock=time.monotonic, seconds=75.0, recursion_limit=12):
        self.tasks, self.intelligence = tasks, intelligence
        self.speech, self.images, self.documents = speech, images, documents
        self.obs, self.clock = observability, clock
        self.seconds, self.recursion_limit = seconds, recursion_limit
        graph = StateGraph(WorkflowState)
        def add_node(name, function):
            def traced(state):
                started = time.monotonic()
                with self.obs.span('workflow.node', {'node': name}) as annotate:
                    try:
                        result = function(state)
                    except Exception:
                        annotate({'outcome': 'unavailable', 'duration_ms': (time.monotonic() - started) * 1000})
                        raise
                    annotate({'outcome': 'unavailable' if result.get('error_code') else 'success',
                              'duration_ms': (time.monotonic() - started) * 1000})
                    return result
            graph.add_node(name, traced)

        add_node('load', self._load)
        for name in ('speech', 'image', 'document', 'typed', 'human', 'resume'):
            add_node(name, self._dispatch)
            graph.add_edge(name, 'refresh')
        add_node('refresh', self._refresh)
        graph.add_edge(START, 'load')
        graph.add_conditional_edges('load', self._kind, {
            'speech': 'speech', 'image': 'image', 'document': 'document',
            'typed': 'typed', 'human': 'human', 'resume': 'resume'})
        graph.add_conditional_edges('refresh', self._outcome, {
            name: name for name in ('awaiting_evidence', 'awaiting_confirmation', 'recapture', 'conflict',
                                    'candidates', 'escalated', 'ready_for_review', 'interrupted',
                                    'submitted', 'reviewed', 'rework_requested')})
        for name in ('awaiting_evidence', 'awaiting_confirmation', 'recapture', 'conflict', 'candidates',
                     'escalated', 'ready_for_review', 'interrupted', 'submitted', 'reviewed', 'rework_requested'):
            add_node(name, lambda state, outcome=name: {'outcome': outcome})
            graph.add_edge(name, END)
        self.graph = graph.compile()

    def _load(self, state: WorkflowState):
        actor, sid, command = state['actor'], state['session_id'], state['command']
        if isinstance(command, WorkflowResume):
            session = self.tasks.get_session(actor, sid)
        else:
            session = self.tasks.require_worker_session(actor, sid)
        if self.clock() >= state['deadline']:
            raise AppError(503, 'workflow_deadline', 'Workflow deadline exceeded before execution.')
        return {'session': session}

    @staticmethod
    def _kind(state: WorkflowState):
        kind = state['command'].kind
        if kind in {'transcribe', 'speech'}:
            return 'speech'
        if kind in {'text', 'record'}:
            return 'typed'
        if kind in {'confirm', 'escalate', 'interrupt'}:
            return 'human'
        return kind

    def _dispatch(self, state: WorkflowState):
        actor, sid, cmd = state['actor'], state['session_id'], state['command']
        if self.clock() >= state['deadline']:
            return {'error_code': 'workflow_deadline'}
        key = 'workflow:' + hashlib.sha256(state['key'].encode()).hexdigest()
        try:
            if isinstance(cmd, WorkflowResume):
                return {}
            if isinstance(cmd, WorkflowInterrupt):
                return {'error_code': 'user_interrupted'}
            if isinstance(cmd, WorkflowTranscribe):
                result = self.speech.transcribe(actor, sid, cmd.audio_id, cmd.options, key)
            elif isinstance(cmd, WorkflowSpeech):
                result = self.speech.extract(actor, sid, cmd.options)
            elif isinstance(cmd, WorkflowText):
                result = self.speech.extract_text(actor, sid, cmd.options)
            elif isinstance(cmd, WorkflowImage):
                result = self.images.analyze(actor, sid, cmd.image_id, cmd.options)
            elif isinstance(cmd, WorkflowDocument):
                result = self.documents.analyze(actor, sid, cmd.document_id, cmd.options)
            elif isinstance(cmd, WorkflowRecord):
                result = self.intelligence.record(actor, sid, cmd.observation, key)
            elif isinstance(cmd, WorkflowConfirm):
                result = self.intelligence.confirm(actor, sid, cmd.confirmation, key)
            elif isinstance(cmd, WorkflowEscalate):
                result = self.intelligence.escalate(actor, sid, cmd.expected_revision, cmd.reason, key)
            else:
                raise ValueError('Unsupported workflow command')
        except ProviderUnavailable:
            return {'error_code': 'provider_unavailable'}
        # Side effects may already be committed by a service. Preserve the result
        # for idempotent replay if the cooperative deadline elapsed.
        return {'result': result.model_dump(mode='json'),
                'error_code': 'workflow_deadline' if self.clock() >= state['deadline'] else None}

    def _refresh(self, state: WorkflowState):
        return {'session': self.tasks.get_session(state['actor'], state['session_id'])}

    @staticmethod
    def _outcome(state: WorkflowState):
        session, result = state['session'], state.get('result') or {}
        if state.get('error_code'):
            return 'interrupted'
        if session.status in {'submitted', 'reviewed', 'rework_requested'}:
            return session.status
        if session.status == 'escalated' or (session.next_action and session.next_action.type == 'escalate'):
            return 'escalated'
        if session.status == 'ready_for_review':
            return 'ready_for_review'
        if any(i.get('code') == 'contradiction' for i in session.issues):
            return 'conflict'
        if any(i.get('code') == 'unconfirmed' for i in session.issues):
            return 'awaiting_confirmation'
        if session.next_action and session.next_action.type == 'recapture':
            return 'recapture'
        if result.get('suggestions') or result.get('candidates'):
            return 'candidates'
        return 'awaiting_evidence'

    def run(self, actor: Profile, session_id: UUID, command: WorkflowCommand, key: str) -> WorkflowResult:
        if not key.strip() or len(key) > 200:
            raise AppError(400, 'invalid_idempotency_key', 'Idempotency-Key must contain 1 to 200 characters.')
        # Recheck authorization even when an idempotency result already exists.
        if isinstance(command, WorkflowResume):
            self.tasks.get_session(actor, session_id)
        else:
            self.tasks.require_worker_session(actor, session_id)

        def execute():
            started = self.clock()
            try:
                # LangSmith tracing can be enabled by environment variables.
                # Explicitly disable it for this graph and all nested calls.
                with tracing_context(enabled=False), self.obs.span('workflow.execute', {'trace_id': str(uuid4())}, root=True) as annotate:
                    try:
                        state = self.graph.invoke({'actor': actor, 'session_id': session_id, 'command': command,
                            'key': key, 'deadline': started + self.seconds},
                            config={'recursion_limit': self.recursion_limit, 'callbacks': []})
                    except Exception:
                        annotate({'outcome': 'unavailable'})
                        raise
                    else:
                        annotate({'outcome': state['outcome']})
                    finally:
                        annotate({'duration_ms': (self.clock() - started) * 1000})
            except GraphRecursionError:
                raise AppError(503, 'workflow_limit', 'Workflow execution limit exceeded.') from None
            return WorkflowResult(id=session_id, session=state['session'], outcome=state['outcome'],
                                  result=state.get('result'), error_code=state.get('error_code'))

        if isinstance(command, WorkflowResume):
            return execute()
        return self.tasks.once(actor, 'workflowEvent', key, [str(session_id), command.model_dump(mode='json')], execute)
