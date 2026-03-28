# 调解员与律师协作平台 (Mediator-Lawyer Collaboration Platform)

这是一个基于 **FastAPI** 的最小可用原型，演示调解员与律师之间的协作流程。该项目包含：

- 用户注册/登录（调解员、律师）
- 案件（case）管理
- 案件内部消息/讨论

## 运行方式

1. 创建并激活 Python 虚拟环境

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

2. 安装依赖

```powershell
pip install -r requirements.txt
```

3. 启动开发服务器

```powershell
uvicorn app.main:app --reload --port 8000
```

4. 打开浏览器并查看 API 文档

- `http://localhost:8000/docs` (Swagger UI)
- `http://localhost:8000/redoc`

## 目录结构

- `app/main.py` - FastAPI 应用入口
- `app/routers/` - 路由模块
- `app/models.py` - 数据模型（Pydantic）
- `app/services/storage.py` - 简易内存存储（仅用于演示，可替换为数据库）

## 下一步

- 将内存存储替换为数据库 (SQLite / PostgreSQL)
- 添加权限校验（只有参与案件的用户才能访问案件）
- 添加文件/文档上传
