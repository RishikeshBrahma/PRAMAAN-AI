"""Read-only task guidance. No model, persistence, raw evidence or free-form echo."""
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.core.errors import AppError
from app.privacy import reject_sensitive
from app.schemas.tasks import Action, Profile
from app.services.intelligence import IntelligenceService


class CopilotQuestion(BaseModel):
    model_config = ConfigDict(extra='forbid', hide_input_in_errors=True)
    question: str = Field(min_length=1, max_length=500, repr=False)
    expected_revision: int = Field(ge=1)


class CopilotReference(BaseModel):
    kind: Literal['session', 'template', 'field', 'observation', 'evidence']
    id: str


class CopilotAnswer(BaseModel):
    mode: Literal['mock'] = 'mock'
    session_id: UUID
    revision: int
    outcome: Literal['guidance', 'human_help']
    answer: str
    references: list[CopilotReference]
    next_action: Action | None = None


QUESTIONS = {
    'What should I do next?': 'next',
    'What evidence is missing?': 'missing',
    'Why does this need confirmation?': 'unclear',
    'How do I resolve a conflict?': 'conflict',
    'What is the task checklist?': 'checklist',
    'अगला कदम क्या है?': 'next',
    'ପରବର୍ତ୍ତୀ ପଦକ୍ଷେପ କଣ?': 'next',
}


def answer_question(intelligence: IntelligenceService, actor: Profile, sid: UUID,
                    question: CopilotQuestion) -> CopilotAnswer:
    tasks, repo = intelligence.tasks, intelligence.repository
    with repo.transaction():
        session = tasks.require_worker_session(actor, sid)
        if session.revision != question.expected_revision:
            raise AppError(409, 'revision_conflict', 'Refresh the task before asking again.')
        reject_sensitive(question.question)
        template, fields, _ = intelligence._template(session)
        snapshot = repo.snapshot(sid, session.revision)
        if snapshot is None:
            raise AppError(409, 'snapshot_unavailable', 'Refresh the task before asking again.')
        topic = {key.casefold(): value for key, value in QUESTIONS.items()}.get(question.question.strip().casefold())
        references = [CopilotReference(kind='session', id=str(sid)),
                      CopilotReference(kind='template', id=f'{template.id}:v{template.version}')]
        outcome = 'guidance'
        action = None
        selected = set()
        if topic == 'next':
            action = session.next_action
            if action:
                text = action.instruction + ' ' + action.reason
                if action.field_key:
                    selected.add(action.field_key)
            else:
                text = 'No next action is registered. Ask your supervisor or assigned expert.'
                outcome = 'human_help'
        elif topic == 'checklist':
            selected = {field.key for field in fields}
            text = 'Registered checklist fields: ' + ', '.join(field.key for field in fields) + '. Follow the backend next action and source requirements.'
        elif topic in {'missing', 'unclear', 'conflict'}:
            codes = {'missing': {'missing', 'source_required'},
                     'unclear': {'unconfirmed', 'invalid', 'context_clarification', 'quality_clarification'},
                     'conflict': {'contradiction'}}[topic]
            issues = [i for i in snapshot.issues if i.code in codes]
            selected = {i.field_key for i in issues}
            text = {'missing': 'Collect only the missing field sources requested by the task.',
                    'unclear': 'Check the original source and context. Confirm or correct only what you observed; unclear numbers remain unconfirmed.',
                    'conflict': 'Compare the cited sources. Recapture or correct with evidence where permitted. Do not guess which value is right; ask the assigned expert if unresolved.'}[topic]
            if selected:
                text += ' Affected checklist fields: ' + ', '.join(sorted(selected)) + '.'
            else:
                text = 'No matching issue is recorded in this revision. Follow the current next action; this does not certify the evidence.'
        else:
            outcome = 'human_help'
            text = 'I do not have grounded guidance for that question. Use a checklist question below, or ask your supervisor or assigned expert. I cannot verify measurements or give professional or safety decisions.'
        # References are drawn only from the authorized session, never from question text.
        references.extend(CopilotReference(kind='field', id=k) for k in sorted(selected))
        for observation in repo.observations(sid):
            if observation.field_key in selected:
                references.append(CopilotReference(kind='observation', id=str(observation.id)))
                references.extend(CopilotReference(kind='evidence', id=str(source.evidence_id)) for source in observation.sources)
        unique = {(ref.kind, ref.id): ref for ref in references}
        return CopilotAnswer(session_id=sid, revision=session.revision, outcome=outcome,
            answer=text, references=list(unique.values())[:64], next_action=action)
