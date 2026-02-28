## 接口自动化测试框架说明

本目录基于 **specs 下的接口文档** 自动生成接口测试用例，使用 **Python + pytest + requests** 实现，并支持两种报告方式：

- **接口文档**：支持两种方式二选一  
  - **单文件**：`specs/api.md`（兼容旧用法）  
  - **按模块拆分**：`specs/` 下多个 md，如 `首页.md`、`账户管理.md`；解析时自动合并，无需改代码。

- **Allure**（推荐）：步骤清晰、请求/响应附件、趋势与分类，适合接口回归。
- **pytest-html**：单文件 HTML，无需额外工具。

### 接口文档按模块拆分（可选）

若希望一个模块一个 md 文件（如 `首页.md`、`账户管理.md`），可运行一次性脚本：

```bash
python3 scripts/split_api_by_module.py
```

会将 `specs/api.md` 按一级标题拆成多个 `specs/模块名.md`。拆分后可将原 `specs/api.md` 删除或备份；解析时若存在 `api.md` 则只读该文件，否则读取目录下全部 `.md` 并合并。

### 目录结构

- `config.py`：基础配置（环境域名、公共 Header 等）
- `spec_parser.py`：解析 `specs/` 下的接口文档（单文件 api.md 或按模块拆分的多个 .md），提取接口信息
- `test_generator.py`：根据解析结果生成测试用例数据结构（含响应体结构配置 `response_schema`）
- `validators.py`：响应体结构校验（必填/选填字段及类型，支持顶层与 `data` 内一层嵌套）
- `logger.py`：日志封装，输出到控制台和 `logs/api_test.log`
- `tests/test_apis_demo.py`：示例测试（**每个接口一条独立用例**，校验状态码 + 响应体结构，并记录请求/响应日志）

### 不参与自动化的配置（忽略文件）

不需要改接口文档，在项目根目录的 **`ignore_apis.yaml`** 里配置即可，列表中的模块/接口会直接跳过不执行。

| 配置项 | 填写内容 | 说明 |
|--------|----------|------|
| **modules** | 模块名（与接口文档里一级标题 `# xxx` 一致，如「首页」「账户管理」） | 该模块下所有接口都不执行 |
| **paths** | 接口路径（与文档里 `**Path：**` 一致，如 `/api/v1/ai/get_jobs`） | 仅该路径的接口不执行（所有方法） |
| **apis**  | 「方法 + 路径」，例如 `GET /api/v1/intern/address` | 只忽略该方法+路径这一条接口（解决同一路径多方法不唯一的问题） |

示例：

```yaml
modules:
  - 账户管理

paths:
  - /api/v1/sales/corp_transfer_order

apis:
  - GET /api/v1/intern/address
  - POST /api/v1/intern/address
```

说明：

- 若某接口在 `apis` 中命中（方法+路径完全一致），则必定跳过。
- 若不在 `apis` 中，但其路径在 `paths` 中，同一路径下所有方法都跳过。
- 若既不在 `apis` 也不在 `paths`，但所属模块在 `modules` 中，该模块所有接口都跳过。
- 未配置或文件不存在时，全部接口都会执行。被忽略的用例在报告中会显示为「跳过」，说明为「已在 ignore_apis.yaml 中配置为不执行」。

### 只跑指定接口（调试开关）

用于单接口或少量接口调试：**开关打开时，只执行 `run_only_apis.yaml` 里配置的模块/接口**，不再跑全量。

| 说明 | 方式 |
|------|------|
| **开关** | 默认 **关闭**。开启方式二选一：① 在 `config.py` 中把 `RUN_ONLY_APIS` 改为 `True`；② 运行时设置环境变量 `RUN_ONLY_APIS=1`（如 `RUN_ONLY_APIS=1 pytest -k home_demo -v`）。 |
| **配置文件** | 项目根目录 **`run_only_apis.yaml`**，格式与 `ignore_apis.yaml` 一致：`modules` / `paths` / `apis`。 |

示例（只跑「系统消息」下的 GET 右上角接口）：

```yaml
# run_only_apis.yaml
modules:
  # - 系统消息
paths:
  # - /api/v1/sys_message/right_top
apis:
  - GET /api/v1/sys_message/right_top
```

- 开关 **关闭**时：不读取 `run_only_apis.yaml`，按原有逻辑跑全量（仍受 `ignore_apis.yaml`、场景占用的接口等影响）。
- 开关 **打开**时：只生成并运行 `run_only_apis.yaml` 中配置的模块/路径/接口对应的单接口用例，便于排查 503 等单接口问题。

### 使用方式（建议）

1. 安装依赖：

```bash
pip install -r requirements.txt
# 或：pip install pytest requests pyyaml pytest-html allure-pytest
```

2. 在 `config.py` 中配置：
   - `BASE_URL`：后端服务域名，如 `https://test-api.xxx.com`
   - 公共请求头、鉴权 Token 等

3. 配置登录账号密码（用于自动获取 Cookie）：

   - 推荐方式：在项目根目录复制一份 `local_auth.example.yaml` 为 `local_auth.yaml`，并填写自己的账号密码：

   ```yaml
   login:
     username: "你的账号"   # 例如手机号 187...
     password: "你的密码"   # 例如 123456
   ```

   - 安全建议：`local_auth.yaml` 仅在本地使用，**不要提交到 git 仓库**。

   - 账号密码的读取优先级（从高到低）：
     1. 显式传入 `login_and_get_cookies(..., username=..., password=...)`
     2. 环境变量 `LOGIN_USERNAME` / `LOGIN_PASSWORD`
     3. 本地配置文件 `local_auth.yaml`
     4. 代码常量 `auth_helper.LOGIN_USERNAME` / `LOGIN_PASSWORD`（默认为空，不推荐直接写死）

4. 运行示例测试（只跑首页接口 demo）并生成报告：

**在 PyCharm 里点击运行按钮：**

- 用 PyCharm 打开项目后，在 `tests/test_apis_demo.py` 里点击用例左侧的绿色运行按钮（或右键 → Run）执行。
- 已配置 `pytest.ini` 与 `conftest.py`，每次运行都会把 Allure 结果写到 **`report/allure-results`**。`report` 在项目根目录（api_test）下，与 **`tests` 平级**，不会生成到 tests 目录下。
- 查看报告任选其一：
  - **PyCharm 装 Allure 插件**：运行完后在项目里右键 `report/allure-results` → “Show Allure Report”（或通过 Tools → Allure → Show Report）。
  - **命令行**：在终端执行 `allure serve report/allure-results`，会用浏览器打开报告。
  - 若不想用 Allure：在 `pytest.ini` 里把 `addopts` 改成 `--html=report/report.html --self-contained-html`，运行后直接打开 `report/report.html`。

**方式一：Allure 报告（推荐，命令行）**

```bash
cd /Users/mac/Downloads/api_test
# 生成 Allure 结果（输出到 report/allure-results）
pytest -k home_demo -vv --alluredir=report/allure-results
# 生成并打开报告（需已安装 Allure：brew install allure 或从 https://allurereport.org 下载）
allure serve report/allure-results
```

或一次性生成静态报告目录后自行打开 `report/allure-report/index.html`：

```bash
allure generate report/allure-results -o report/allure-report --clean
# 用浏览器打开 report/allure-report/index.html
```

**方式二：pytest-html 单文件报告**

```bash
pytest -k home_demo -vv --html=report_home.html --self-contained-html
```

执行完成后，用浏览器打开 `report_home.html` 即可查看。

5. 后续你可以：
   - 在 `test_generator.py` 的 `RESPONSE_SCHEMA_BY_PATH` 里为其他接口配置响应结构（`required`/`data_required` 等），或扩展数据驱动
   - 在 `testdata/` 目录中为不同接口编写多组测试数据（params/json/expect），支持：
     - 不同入参
     - 不同 `expect.status_code`
     - 不同 `expect.body_contains`（校验响应体包含某些字符串）
     - 动态变量渲染（秒级时间戳）：`{{ now_ts }}`、`{{ now_minus_30d_ts }}`
   - 为不同模块增加解析函数和测试文件，实现**全量接口 + 全量报告自动生成**

### 响应体结构校验

- 每个接口的期望响应结构在 `test_generator.py` 的 `RESPONSE_SCHEMA_BY_PATH` 中按 path 配置。
- 未配置的接口使用通用结构：仅校验顶层必填 `code`、`msg`。
- 校验逻辑在 `validators.py`：支持顶层必填/选填及类型，以及 `data` 内一层必填/选填及类型（如 `interview_days`、`interview_num`）。

此外，在 `expect` 中还支持：

- `body_contains`: string 或 [string, ...]，用于断言响应 body 中必须包含某些关键词。

### 每个接口一条独立用例

- 用例通过 `@pytest.mark.parametrize(..., ids=lambda c: c["id"])` 实现：**每个接口在报告中显示为一条独立用例**（如 `test_home_api_single[api_v1_home_info_GET]`），便于按接口查看通过/失败。

### Allure 报告内容说明

- **Epic / Feature**：接口自动化 → 首页接口，便于在报告中按模块筛选。
- **用例标题**：使用接口名称（`case["name"]`），便于一眼识别。
- **步骤与附件**：每个用例包含两步——「请求 METHOD path」与「校验状态码与响应体」；请求体（method、url、params、json）与响应体（状态码 + 内容）会作为附件挂在对应步骤下，失败时可直接在报告中查看请求与响应。
- **环境信息**：在报告中展示当前 `BASE_URL`（来自 `conftest`）。

### 日志输出

- 日志封装在 `logger.py`，默认输出到：
  - 控制台
  - 文件：`/Users/mac/Downloads/api_test/logs/api_test.log`
- 每条用例会在日志中记录：
  - 用例 id、名称
  - 请求方法、URL、参数、请求体
  - 响应状态码、响应体前 500 字符（防止日志过长）



