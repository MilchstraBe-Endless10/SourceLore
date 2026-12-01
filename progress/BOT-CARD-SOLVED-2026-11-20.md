# Bot 模式内嵌知识卡片 —— 已打通（2026-11-20 10:17）

## 结论

SourceLore 仓库知识卡片已在 **Bot 模式（Tobs）「频道列表 / 消息」那一层**真实渲染并可展开阅读正文。
实测证据（Playwright 直连 45509）：

```
slWatch armed, build=2026-11-20-1017
UI injected into Bot surface
repos=3 → cards=3
state: {status:"ok", cards:3, err:""}
anchor: DIV.bh-message-content h=956
文档：项目总览(4节) / README 原文(15节) / 文件结构(2节) / 模块与依赖(2节) / 知识主张与证据(2节)
每节带 来源：README.md 溯源
```

## 最终架构（三层，缺一不可）

1. **host 挂 document.body**，绝不进 React 子树。
   Bot 的 `.bh-content` 是 React 直接渲染的，往里塞节点会被重渲染清掉。
2. **rAF 跟随 `.bh-message-content` 的几何位置**做 fixed 浮层。
   `.bh-message-content` 属于 dockview 壳，不在 React 子树内，稳定。
3. **数据与 DOM 解耦**：`SL_STATE` 模块级持有结果，UI 只负责画。
   host 被重建后重挂载能立刻用已有数据出图。

## 关键坑（都踩过，别再踩）

| 坑 | 现象 | 正解 |
|---|---|---|
| React hooks 在该挂载点不生效 | 初始 state 能渲染，`useEffect` 一次不触发 | 全走原生 DOM，不用 hooks |
| 塞进 `.bh-content` | 插入→被删→再插入，永远停在「正在读取…」 | 挂 body + fixed 定位 |
| 塞进 `.dv-view-container` | 左栏冒出卡片残影、布局撑乱 | 只用 `.bh-message-content` 做锚点 |
| `var d = props.data` 写在 `var docs = d.documents` 之后 | `TypeError: Cannot read properties of undefined (reading 'documents')` 炸掉整个 Welcome | 变量先定义后使用 |
| 文档正文读 `summary`/`body` | 只显示标题 | 正文在 `doc.sections[].{heading, body, refs}` |
| 局部替换代码块 | 连带删掉了 `slWatch`/`slInject`/`slFindAnchor`/`slFollow`，`slWatch()` 变未定义且被 catch 吞掉 | 改动后用 `grep -n "^  function sl"` 核对函数清单是否完整 |
| 监听 console 太晚 | 看不到早期日志 | Playwright `addInitScript` 在页面脚本前 hook |

## 验证脚本

`~/sl_shots/v8.mjs`（Playwright + 系统 chromium，无需下载浏览器）。
端口从 `ss -ltnp | grep MainThread` 取；cookie 从 `~/.dsh-web/main-cookie.json`。

## 文件

- 插件：`SourceLore/plugin/dsh-sourcelore-cards/client.js`（BUILD `2026-11-20-1017`）
- UI 补丁：`@botharness/ui/lib/client.js` 的 `Welcome` 加了 `__bhHomeSlots__` 渲染（备用路径，当前不依赖它）
