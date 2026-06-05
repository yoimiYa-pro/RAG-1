# Frontend (M1)

Vue 3 + Element Plus + Vite。对接后端 M2 REST + SSE（开发时代理到 `http://127.0.0.1:8000`）。

## 开发

```bash
cd frontend
npm install
npm run dev
```

浏览器打开 http://localhost:5173 。请先启动后端（见仓库根目录 README）。

## 构建与测试

```bash
npm run build
npm run test
```

## 功能

- 文档上传 / 列表 / 删除
- 会话侧栏：新建、切换、历史消息
- 对话：SSE 流式打字机、出处折叠展示
- 统一 API 错误提示（`code` / `message`）
