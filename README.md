# CPMS · 网络安全等级保护管理系统（基础版）

把 GB/T 22239—2019 的条款拆成可逐条填报的测评项：填措施、挂证据、判符合性，由判定自动推导得分率与差距清单，并导出测评报告。面向单机、单单位的安全自查场景，SQLite 零配置启动。

> 本仓库是**基础版**源码。专业版在此之上提供管理中心八模块（制度 / 流程 / 培训 / 审计 / 应急 / 安全 / 人员 / 采购）、完整版报告（GB/T 28448 结构）、证据包导出、合规态势看板、备案管理、条款维护与品牌设置，其实现不在本仓库。

## 功能

| 分组 | 页面 | 说明 |
|---|---|---|
| 工作台 | 首页 | 任务进度、判定覆盖率、风险分布 |
| 测评中心 | 测评任务 | 按等级自动生成测评项：一级 59 / 二级 137 / 三级 211 / 四级 230 |
| 测评中心 | 差距清单 | 不符合与部分符合自动生成；改判回符合只转待复核，不删除 |
| 测评中心 | 定级对象 | 单位 + 应用两层归属，等级、备案号、扩展要求 |
| 测评中心 | 证据库 | 证据编号 `{任务}-{章节}-{序号}`，一证可挂多项，作废不断号 |
| 信息中心 | 法律法规 | 内置 13 部法规，原文随镜像分发 |
| 信息中心 | 行业标准 | 内置 13 项标准，原文随镜像分发 |
| 基础数据 | 条款库 | 一至四级共 637 项，可按等级切换浏览 |
| 系统管理 | 单位 / 应用 / 用户 / 角色 / 操作日志 / 系统配置 | 单位与应用维护、角色权限矩阵、配置阈值 |
| 系统管理 | 版本信息 / 授权导入 | 当前版本与能力边界；授权码导入 |

测评主流程：单位 → 应用 → 定级对象 → 测评任务 → 填报（措施 + 判定 + 证据）→ 复核 → 算分 → 差距整改 → 报告。

## 快速开始（Docker，推荐）

```bash
docker run -d --name cpms \
  -p 8001:8001 \
  -v cpms_data:/app/data \
  -v cpms_media:/app/media \
  -e CPMS_ADMIN_PASSWORD='换成一个足够复杂的口令' \
  registry.cn-hangzhou.aliyuncs.com/myopensoftware/cpms-base:3.4
```

访问 <http://127.0.0.1:8001/>，账号 `admin`。

- 不传 `CPMS_ADMIN_PASSWORD` 时，首启随机生成 16 位密码，**只在容器日志里打印一次**：
  `docker logs cpms | grep 初始密码`
- 容器内固定监听 8001，宿主机端口可改；被反向代理时补 `CPMS_ALLOWED_HOSTS` 与 `CPMS_CSRF_TRUSTED_ORIGINS`。
- 数据落在两个卷：`/app/data`（SQLite 库 + 密钥 + 自动备份）与 `/app/media`（上传附件、法规原文）。
- 首次启动自动用镜像内种子库初始化；`-e CPMS_RESET=1` 可在下次启动时重置（旧库自动备份到 `/app/data/backup-<时间>.sqlite3`）。

也可以直接用 compose：

```bash
CPMS_ADMIN_PASSWORD='...' docker compose up -d
```

## 源码运行

需要 Python 3.12。

```bash
pip install -r docker/requirements-base.txt

python manage.py migrate
python manage.py initdata --skip-demo      # 条款 211 + 法规标准条目；--skip-demo 不写示例业务数据
python manage.py seed_levels               # 补一 / 二 / 四级条款（幂等）
python manage.py ensure_admin              # 建管理员；密码取 CPMS_ADMIN_PASSWORD，缺省随机并打印
python manage.py seed_docs                 # 挂载 seed_media 里的法规标准原文（不覆盖已有）
python manage.py runserver 8001
```

生产用 Waitress：

```bash
python -m waitress --host=0.0.0.0 --port=8001 --threads=4 cpms.wsgi:application
```

配置走环境变量，可复制 `.env.example` 为 `.env`；支持的键见该文件注释（`CPMS_EDITION`、`CPMS_DB`、`CPMS_SQLITE_PATH`、`CPMS_SECRET_KEY`、`CPMS_DEBUG`、`CPMS_ALLOWED_HOSTS`、`CPMS_CSRF_TRUSTED_ORIGINS`、`CPMS_ADMIN_PASSWORD`）。

## 目录

```
cpms/            配置（settings / urls / wsgi）
core/
  models.py      业务表
  services/      编号、得分、差距、任务、证据、文件、报告
  views/         基础版页面视图
  seed_items.py  三级 211 条测评项
  seed_levels.py 一 / 二 / 四级条款（59 / 137 / 230）
  seed_info.py   13 部法规 + 13 项标准
edition/         版本能力表、菜单注册表、路径门禁、授权校验
templates/       页面模板
static/css/      样式
docker/          依赖清单、容器入口
seed_media/      随镜像分发的法规与标准原文（不入版本库）
```

## 数据与备份

- 附件与数据库必须同批备份：只备库会让报告里的证据断链。
- 容器部署直接备份 `/app/data` 与 `/app/media` 两个卷。
- 升级镜像前先备份数据卷；降级不保证迁移兼容。

## 说明

- 一 / 二 / 四级条款为**要点摘编**，不是逐字原文；正式测评请以标准正式文本为准。三级条款同为要点摘编，原文条款号需自行核对。
- 法规与标准原文版权归原发布机构，随镜像分发仅为便于查阅，不构成再许可。
- 得分与结论由判定推导，阈值可在「系统配置」调整，**仅供参考**；正式结论以测评机构出具的报告为准。
- 版本裁剪由启动配置 `CPMS_EDITION` 决定，属产品分层而非版权保护；授权码只约束版本与定级对象数量。

## 许可

源码用于学习与内部自查。如需商用授权或专业版能力，请联系作者。
