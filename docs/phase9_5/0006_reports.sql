CREATE TABLE pramaan.reports (
    id UUID NOT NULL, 
    session_id UUID NOT NULL, 
    version INTEGER NOT NULL, 
    payload JSONB NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    PRIMARY KEY (id), 
    UNIQUE (session_id, version), 
    CHECK (version > 0), 
    FOREIGN KEY(session_id) REFERENCES pramaan.task_sessions (id)
);

CREATE TABLE pramaan.expert_reviews (
    id UUID NOT NULL, 
    report_id UUID NOT NULL, 
    session_id UUID NOT NULL, 
    reviewer_id UUID NOT NULL, 
    payload JSONB NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    PRIMARY KEY (id), 
    UNIQUE (report_id), 
    FOREIGN KEY(report_id) REFERENCES pramaan.reports (id), 
    FOREIGN KEY(session_id) REFERENCES pramaan.task_sessions (id), 
    FOREIGN KEY(reviewer_id) REFERENCES pramaan.profiles (id)
);

ALTER TABLE pramaan.reports ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE pramaan.reports FROM PUBLIC;

CREATE TRIGGER immutable_rows BEFORE UPDATE OR DELETE ON pramaan.reports FOR EACH ROW EXECUTE FUNCTION pramaan.reject_intelligence_change();

CREATE TRIGGER immutable_truncate BEFORE TRUNCATE ON pramaan.reports FOR EACH STATEMENT EXECUTE FUNCTION pramaan.reject_intelligence_change();

ALTER TABLE pramaan.expert_reviews ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON TABLE pramaan.expert_reviews FROM PUBLIC;

CREATE TRIGGER immutable_rows BEFORE UPDATE OR DELETE ON pramaan.expert_reviews FOR EACH ROW EXECUTE FUNCTION pramaan.reject_intelligence_change();

CREATE TRIGGER immutable_truncate BEFORE TRUNCATE ON pramaan.expert_reviews FOR EACH STATEMENT EXECUTE FUNCTION pramaan.reject_intelligence_change();

DO $$ DECLARE r text; BEGIN
      FOREACH r IN ARRAY ARRAY['anon','authenticated'] LOOP
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) THEN
          EXECUTE format('REVOKE ALL ON TABLE pramaan.reports, pramaan.expert_reviews FROM %I', r);
        END IF;
      END LOOP;
    END $$;

