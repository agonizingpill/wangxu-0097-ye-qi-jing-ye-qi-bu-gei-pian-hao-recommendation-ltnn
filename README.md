# 夜骑径 · 夜骑补给偏好推荐

栖原松鹭夜骑组有 24 名骑友，两名领骑负责把练习线和补给站交接给不同小组。过去从共享表格复制“夜班营业”备注，再在聊天里问绕路多远、上次哪一站有用。跨零点容易误读营业日，离骑行线很远的站看上去在同一城区，领骑也很难从零散回复辨别小组偏好。夜骑径把路线点、排班共享表与骑后观察衔接起来，生成适用于具体档案和出发时刻的候选补给清单。

| 账号 | 演示密码 | 权限 |
|---|---|---|
| viewer | `viewer-wangxu-demo` | 查询练习线、供给点、档案、建议和反馈 |
| operator | `operator-wangxu-demo` | 维护组档案，安排建议和写入骑后反馈 |
| admin | `admin-wangxu-demo` | 同时可以暂停和恢复补给点发布 |
| lead-a | `lead-a-wangxu-demo` | 领骑甲（operator 权限），对同一建议单同一站投一票 |
| lead-b | `lead-b-wangxu-demo` | 领骑乙（operator 权限），对同一建议单同一站投一票 |

## 一次夜间练习

1. 23:00，领骑确认《青枫桥-北滩练习点.csv》三个路线点，定速 20 千米每小时。
2. 23:05，管理员收到《江廊夜柜-冷柜检修.md》，暂停夜柜发布。
3. 23:30，松鹭组核对饮水、快修、补食三项基础权重 4、3、6，绕行预算 1 千米。
4. 23:50，发车建议进入 Worker。龙汀夜间饮水台和北滩快修架在各自预计到达时营业。双榆补食亭已经闭店，澄坡补给亭超预算。
5. 次日 00:20，领骑标记北滩快修架有用，记录原因。对没被建议的日间补食亭提交反馈会收到 409。
6. 次日 23:50，同组同路的建议中快修架升到首位。重查昨日的建议仍按旧时点读取，过去的数据不会从未来反馈取值。
7. 同时，直行练习组按 0.08 千米绕行预算生成另一张建议单；两个档案的反馈独立。

上述记录和练习线为合成数据。启动时预置路线、五个补给点、一份档案，并无预写推荐和反馈。

## 推荐口径

对每站扫描相邻路线点。若一段的起终点为 A、B，而补给点为 S，绕行是 `d(A,S)+d(S,B)-d(A,B)`。选绕行最短的一段，再用累计先行距离、该段到 S 的距离和路线时速算预计抵达。营业按 UTC+08 本地钟点，结束分钟不营业，跨零点营业区间同时涵盖深夜和凌晨。暂停或超过档案预算的站点被滤掉。

每个候选的分数为类别基础权重加行为加分，减去 `0.75 × 绕行千米数`。单次好评/跳过的初始加分分别为 1.6 和 -1.2；以实际反馈时点计龄、半衰期 14 天，按类别合计后截在 [-4, 4]。贡献只取出发时间已有的记录。最多返回十站；无合格站时成功返回零条。相同路线、时点、库存发布状态和行为输入会给出同样结果。坐标用于合成场景的平面近似，未接道路和实时路况。已生成的建议保留当时分数，同时标注站点当前发布状态。

两名领骑可以对同一张建议单里的同一站各补报一张好评或跳过票，每位领骑在该站只有一票（`rider_feedback` 以 `(run_id, stop_code, rider_code)` 唯一；反馈体可用 `rider_code` 代表领骑，缺省取登录账号，另可用 `arrived_at` 记录实到时间，缺省回退 `observed_at`）。计票口径：

- 两票同向（同为好评或同为跳过）时合并为一票，按两张票中较早的实到时间衰减，只产生一次加减分，较晚的票在核对明细中保留但不计贡献。
- 两票方向相反时该组暂不计分（`pending_conflict`），等待裁定。
- 裁定 `POST /recommendations/{run_id}/stops/{stop_code}/adjudication`（另有 `/feedback/{stop_code}/adjudicate`、`/recommendations/{run_id}/adjudications`、`POST /adjudications` 等入口，可用 `winner_vote_id`、`winner_rider_code` 或 `winner`/`decision` 指定获选票，可带 `idempotency_key`）；裁定后以获选票的实到时间衰减，落选票不计分。同一裁定重试（含并发重试）只回放原裁定，不重复加减分；改判返回 409。
- 生效票的实到（到站）时间晚于本次出单出发时间时，该组不计分。
- 补报、裁定与出单并发时，出单事务只读取已入账的票和裁定，先提交的变动算进本次排名；每个建议单在出单时把计分票、合并/裁定方式和每张票的衰减贡献固化到 `recommendation_runs.feedback_accounting`，`GET /recommendations/{id}` 的 `scoring`/`contributions` 与各站 `votes` 可核对；`GET /recommendations/{id}/stops/{stop_code}/feedback?departure_at=...` 可按指定出发锚点复核单组贡献。已发排名和快照不随后续补报、裁定改变。

## 启动与接口

```bash
cp .env.example .env
docker compose up --build -d --wait
docker compose exec -T backend python -m scripts.seed_demo
curl http://127.0.0.1:18396/health
```

| 服务接口 | 地址 |
|---|---|
| Nginx 网关 | http://127.0.0.1:18396 |
| FastAPI / OpenAPI | http://127.0.0.1:19396/openapi.json |
| PostgreSQL | 127.0.0.1:17896 |

从 `POST /auth/login` 取令牌并发送 `Authorization: Bearer <token>`。在 `backend/` 下用 Python 3.11.2 执行 `pip install -r requirements.txt`，按 `.env.example` 设置直连数据库和 Redis 的配置，再分别运行 `uvicorn main:app` 与 `python -m core.queue_worker` 可本地开发。

| 业务职责 | 入口与源文件 |
|---|---|
| 路线顺序与时段表 | `GET /routes/{code}`、`GET /supply-stops`；`domain/route_catalog.py`、`stops.py`、`schedule.py` |
| 档案和实际反馈 | `POST /profiles/{code}`、`POST /recommendations/{id}/feedback`、`GET /recommendations/{id}/feedback`；`domain/profiles.py`、`feedback.py` |
| 双领骑合并、裁定与计票核对 | `POST /recommendations/{id}/stops/{stop}/adjudication`、`GET /recommendations/{id}/scoring`、`GET /recommendations/{id}/stops/{stop}/feedback`；`domain/adjudication.py`、`domain/feedback_routes.py`、迁移 `013_lead_votes.sql` |
| 排名与详情 | `POST /recommendations`、`GET /recommendations/{id}`；`domain/geometry.py`、`ranking.py`、`recommendations.py` |

Python 3.11.2、FastAPI、PostgreSQL 16、Redis 7 和 Nginx 组成服务，五个容器各自配置健康检查。数据库保留持久任务与结构化建议，Redis 提供 Worker 心跳，网关代理 FastAPI。项目配置包括端口、数据库/Redis 连接、JWT 机密、演示数据开关和演示账号密码，见 `.env.example`。上架状态与反馈类型枚举在 `backend/domain/contracts.py`、`010_routes_stops.sql` 与 `012_rider_feedback.sql` 中对应；双领骑票、裁定与计票快照见 `013_lead_votes.sql`；补给类别在迁移和排名逻辑定义。

许可见 [LICENSE](LICENSE)。
