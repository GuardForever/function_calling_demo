# Dify 自定义工具完整指南

这份文档说明如何把 `dify_custom_tool_server.py` 接到 Dify 的“创建自定义工具”界面，并在 Agent 中启用。

适用场景：
- 你在 Dify（可能是 Docker 部署）里，需要调用本机/内网的 HTTP 工具接口
- 你希望知道 Schema 怎么写、每个字段什么意思、怎么排错

---

## 1. 先启动工具服务

在包含 `dify_custom_tool_server.py` 的目录执行：

```powershell
E:\python\main\python.exe -m uvicorn dify_custom_tool_server:app --host 0.0.0.0 --port 8011
```

说明：
- `--host 0.0.0.0`：允许外部访问（Docker 容器才能连到）
- `--port 8011`：工具服务端口

检查服务是否正常：

```powershell
curl http://127.0.0.1:8011/health
```

预期返回：

```json
{"ok": true}
```

OpenAPI 文档地址：

```text
http://127.0.0.1:8011/openapi.json
```

---

## 2. Docker 部署 Dify 时的地址要点

如果 Dify 是 Docker 运行，`127.0.0.1` 指向容器自身，不是你的宿主机。

请按下面方式填服务地址：

1. Docker Desktop（Windows/macOS）  
`http://host.docker.internal:8011`

2. Linux Docker（需加 host 映射）  
启动 Dify 容器时增加：

```bash
--add-host=host.docker.internal:host-gateway
```

然后仍使用：

```text
http://host.docker.internal:8011
```

如果你不方便改容器，也可以直接用宿主机局域网 IP（例如 `http://192.168.x.x:8011`）。

---

## 3. Dify 里如何创建“自定义工具”

在你截图的“创建自定义工具”弹窗里：

1. 名称：填 `weather_tool`（可自定义）
2. Schema：有两种方式
- 方式 A：点击“从 URL 导入”，填 `http://<可访问地址>:8011/openapi.json`
- 方式 B：手动粘贴下面第 4 节的 Schema
3. 鉴权方法：点齿轮，选 Header/API Key（按你版本 UI）
- Header 名：`X-API-Key`
- Header 值：`demo-key-123`
4. 保存

保存后，Dify 会识别出工具方法（`POST /dify/tools/get_weather`，`operationId=get_weather`）。

---

## 4. 可直接粘贴的 OpenAPI Schema

把 `YOUR_BASE_URL` 改成你在 Dify 容器中可访问的地址，例如 `http://host.docker.internal:8011`。

```json
{
  "openapi": "3.0.3",
  "info": {
    "title": "Dify Custom Weather Tool",
    "version": "1.0.0",
    "description": "Weather tool for Dify custom tool calling"
  },
  "servers": [
    {
      "url": "YOUR_BASE_URL"
    }
  ],
  "paths": {
    "/dify/tools/get_weather": {
      "post": {
        "operationId": "get_weather",
        "summary": "Get weather by city and date",
        "description": "Return structured weather data",
        "security": [
          {
            "ApiKeyAuth": []
          }
        ],
        "requestBody": {
          "required": true,
          "content": {
            "application/json": {
              "schema": {
                "type": "object",
                "properties": {
                  "city": {
                    "type": "string",
                    "description": "City name, for example Shanghai"
                  },
                  "date": {
                    "type": "string",
                    "description": "Date in YYYY-MM-DD format"
                  }
                },
                "required": ["city", "date"]
              }
            }
          }
        },
        "responses": {
          "200": {
            "description": "Tool response",
            "content": {
              "application/json": {
                "schema": {
                  "type": "object",
                  "properties": {
                    "ok": { "type": "boolean" },
                    "tool": { "type": "string" },
                    "data": {
                      "type": "object",
                      "properties": {
                        "city": { "type": "string" },
                        "date": { "type": "string" },
                        "weather": { "type": "string" },
                        "temperature_c": { "type": "number" },
                        "humidity": { "type": "number" }
                      }
                    },
                    "message": { "type": "string" }
                  }
                }
              }
            }
          }
        }
      }
    }
  },
  "components": {
    "securitySchemes": {
      "ApiKeyAuth": {
        "type": "apiKey",
        "in": "header",
        "name": "X-API-Key"
      }
    }
  }
}
```

---

## 5. Schema 字段讲解（重点）

1. `openapi`
- OpenAPI 版本，建议 `3.0.3`

2. `info`
- 工具元信息（名称、版本、说明）

3. `servers`
- Dify 调用工具时的基础地址
- 最容易出错的地方：Docker 场景不能写 `127.0.0.1`

4. `paths`
- 每个接口路径和方法定义
- 这里我们定义的是 `POST /dify/tools/get_weather`

5. `operationId`
- 工具方法唯一标识，建议短且稳定
- 模型会优先识别这个名字作为工具函数名

6. `security`
- 指定该接口需要哪种鉴权方案
- 对应 `components.securitySchemes.ApiKeyAuth`

7. `requestBody`
- 定义调用这个工具需要传什么参数
- `required` 列表告诉模型必填项

8. `responses`
- 定义工具返回结构
- 返回结构越稳定，模型二次总结越准确

9. `components.securitySchemes`
- 定义鉴权类型，这里是 Header API Key
- `name: X-API-Key` 必须和后端代码保持一致

---

## 6. Agent 提示词建议

在 Agent 的提示词里加上这段，工具调用准确率会更高：

```text
你是一个助手。涉及天气查询时，必须先调用 get_weather 工具，不要编造天气数据。
参数要求：
1) city 必填
2) date 必须是 YYYY-MM-DD
最终回答使用简体中文。
```

---

## 7. 快速测试

测试问题：

```text
帮我查一下 Shanghai 在 2026-05-30 的天气
```

成功表现：
- Dify 调用了 `get_weather`
- 返回中能看到工具结果
- 最终答案使用了工具返回数据

---

## 8. 常见报错与排查

1. `Reached maximum retries (0)`  
原因：Dify 连不上工具地址  
处理：把 `servers.url` 改成 `host.docker.internal` 或宿主机 IP

2. `401 Invalid X-API-Key`  
原因：鉴权头不一致  
处理：确认 Dify 配置里 Header 是 `X-API-Key: demo-key-123`

3. `422 Unprocessable Entity`  
原因：参数格式不对（常见 `date` 不是 `YYYY-MM-DD`）  
处理：修正参数约束或在提示词里强化

4. Dify 导入 Schema 失败  
原因：Schema 不是合法 JSON 或 URL 不可达  
处理：先浏览器打开 `openapi.json`，确认可访问再导入

---

## 9. 当前服务对应代码说明

对应文件：`dify_custom_tool_server.py`

主要点：
- `WeatherToolInput`：校验 `city/date`
- `_verify_api_key`：校验 `X-API-Key`
- `POST /dify/tools/get_weather`：Dify 真正调用的工具接口
- `GET /health`：健康检查

如果你要改成业务工具（如查订单），只需：
1. 改输入模型字段
2. 改接口路径和业务逻辑
3. 同步更新 Schema 的 `paths` 和参数定义
