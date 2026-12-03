-- 两位领骑对同一张建议单、同一站各投一票：
-- 原 rider_feedback 以 (run_id, stop_code) 为主键，只能存一条反馈；
-- 这里改为每条票一个代理主键，并以 (run_id, stop_code, rider_code) 保证每人一票。
ALTER TABLE rider_feedback
    DROP CONSTRAINT IF EXISTS rider_feedback_pkey;

ALTER TABLE rider_feedback
    ADD COLUMN IF NOT EXISTS id bigint GENERATED ALWAYS AS IDENTITY;

-- 领骑身份：优先取请求体里的 rider_code（或登录账号），同一领骑在同一站只能有一票。
ALTER TABLE rider_feedback
    ADD COLUMN IF NOT EXISTS rider_code text NOT NULL DEFAULT 'operator';

-- 投票对应的登录用户（通过账号投票时回填；以 rider_code 显式补报时可为空）。
ALTER TABLE rider_feedback
    ADD COLUMN IF NOT EXISTS rider_user_id bigint REFERENCES users(id);

-- 实到时间：领骑实际抵达该站的时刻，是同向合并取较早时间与衰减计龄的基准；
-- 为空时回退到 observed_at（原有反馈时点口径）。
ALTER TABLE rider_feedback
    ADD COLUMN IF NOT EXISTS arrived_at timestamptz;

-- 补报重试的幂等键（可选）。
ALTER TABLE rider_feedback
    ADD COLUMN IF NOT EXISTS idempotency_key text;

ALTER TABLE rider_feedback
    ADD CONSTRAINT rider_feedback_pkey PRIMARY KEY (id);

ALTER TABLE rider_feedback
    ADD CONSTRAINT rider_feedback_run_stop_rider_key
    UNIQUE (run_id, stop_code, rider_code);

ALTER TABLE rider_feedback
    ADD CONSTRAINT rider_feedback_idempotency_key UNIQUE (idempotency_key);

CREATE INDEX IF NOT EXISTS rider_feedback_run_stop
    ON rider_feedback(run_id, stop_code);

-- 相反方向的两张票暂不计分；一次裁定为每个 (run, stop) 组选出一张获选票。
-- 组上的唯一约束保证同一冲突组只有一条裁定，重复提交同一裁定只会读到原记录。
CREATE TABLE IF NOT EXISTS feedback_adjudications (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id bigint NOT NULL,
    stop_code text NOT NULL,
    winning_vote_id bigint NOT NULL REFERENCES rider_feedback(id),
    winner_rider_code text NOT NULL,
    winner_verdict text NOT NULL CHECK (winner_verdict IN ('helpful', 'skipped')),
    idempotency_key text,
    decided_by text,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT feedback_adjudications_group_key UNIQUE (run_id, stop_code),
    CONSTRAINT feedback_adjudications_idempotency_key UNIQUE (idempotency_key),
    FOREIGN KEY (run_id, stop_code) REFERENCES stop_suggestions(run_id, stop_code)
);

CREATE INDEX IF NOT EXISTS feedback_adjudications_run_stop
    ON feedback_adjudications(run_id, stop_code);

-- 出单时固化的计分票核对快照：计分票、合并/裁定方式、各自衰减贡献。
-- 已发建议的排名与这份快照都不再随后续补报、裁定改变。
ALTER TABLE recommendation_runs
    ADD COLUMN IF NOT EXISTS feedback_accounting jsonb;
