# Phase 1H-B 知识库可复制技术实现手册任务包与验收

## 任务目标

在现有日常使用维护手册之外，新增一份面向其他项目和团队的技术实现手册，使接收者能够从空 Git 仓库复刻增量知识库，而不依赖物业项目上下文。

## 交付范围

- 事实源与派生索引边界。
- SQLite schema、FTS5、功能 catalog、Git 版本索引和关系图设计。
- 文件哈希增量同步、删除处理、manifest 和同步事务。
- 需求、接口、测试、数据表和页面实体抽取。
- CLI、HTTP API、Web UI、运维脚本和 CI 门禁。
- 多语言适配、团队共享服务和 RAG/图数据库演进路径。
- 常见失败、解决方式和上线验收清单。

## 禁止范围

- 不修改业务数据库和业务 API。
- 不引入新的运行时依赖。
- 不执行主分支合并、生产部署或外部数据传输。
- 不在文档中包含密钥、数据库密码或个人隐私数据。

## 验收标准

- [x] 手册可独立阅读，不要求读者先理解物业小程序业务。
- [x] 手册内容与当前 `store.py`、`server.py`、脚本和 catalog 实现一致。
- [x] 包含从空仓库落地的阶段步骤和最终验收清单。
- [x] 包含本地 SQLite 到团队共享 PostgreSQL/pgvector/图数据库的演进边界。
- [x] 根 README 和知识库 README 提供有效相对链接。
- [x] `./scripts/verify.sh --quick` 通过。

## 验收命令

```bash
python3 -m json.tool knowledge_base/catalog/features.json >/dev/null
./knowledge_base/verify.sh --quick
./scripts/verify.sh --quick
```

## 回滚

通过普通 Git revert 或后续提交删除手册及对应 README/catalog/验证引用，不改写共享历史。
