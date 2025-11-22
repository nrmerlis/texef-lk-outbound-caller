# MCP (Model Context Protocol) Setup

Este proyecto usa el **soporte nativo de LiveKit Agents para MCP** para cargar herramientas dinámicamente desde un servidor MCP externo.

## Configuración

### 1. Variable de Entorno

Agrega la siguiente variable a tu archivo `.env.local`:

```bash
MCP_SERVER_URL=https://texef.app.n8n.cloud/mcp/4710b212-030c-4672-a648-f3533e6b7741
```

### 2. Instalar Dependencias

```bash
pip install -r requirements.txt
```

Esto instalará `livekit-agents[mcp]`, que incluye todo lo necesario para la integración MCP.

## Cómo Funciona

### Arquitectura

```
┌─────────────────────────────────────────────┐
│         LiveKit Agent                       │
│       (outbound-caller)                     │
│                                             │
│  ┌────────────────────────────────────┐    │
│  │  LiveKit MCP Support (Native)      │    │
│  │  mcp.MCPServerHTTP()                │    │
│  └──────────────┬──────────────────────┘    │
└─────────────────┼───────────────────────────┘
                  │
                  │ SSE/HTTP
                  │
                  ▼
┌─────────────────────────────────────────────┐
│         MCP Server (N8N Cloud)              │
└──────────────────┬──────────────────────────┘
                   │
                   │ connects to
                   │
                   ▼
┌─────────────────────────────────────────────┐
│  Google Calendar │ Google Sheets │ Date/Time│
└─────────────────────────────────────────────┘
```

### Flujo de Carga de Herramientas

1. **Al crear el agente**: 
   - El constructor de `OutboundCaller` configura `mcp_servers` con la URL del servidor
   - LiveKit Agents se conecta automáticamente al servidor MCP

2. **Carga automática de herramientas**:
   - LiveKit consulta al servidor MCP por las herramientas disponibles
   - Las herramientas se cargan y registran automáticamente
   - No se requiere código manual para wrappers

3. **Uso de herramientas**:
   - El LLM ve y puede usar las herramientas MCP como cualquier otra herramienta
   - Cuando se llama una herramienta, LiveKit maneja la comunicación con el servidor MCP

### Herramientas Disponibles

El servidor MCP actualmente expone:

- **Date_Time**: Manipular fechas y horas
- **Get_many_events_in_Google_Calendar**: Obtener eventos del calendario
- **Create_an_event_in_Google_Calendar**: Crear nuevos eventos
- **Append_or_update_row_in_sheet_in_Google_Sheets**: Guardar datos en Sheets

## Archivos Relevantes

### `agent.py`
Punto de entrada principal:
- Configura `mcp_servers` en el constructor de `OutboundCaller`
- LiveKit carga automáticamente las herramientas del servidor MCP
- Código simple de 3 líneas para configurar MCP:

```python
mcp_server_url = os.getenv("MCP_SERVER_URL")
if mcp_server_url:
    mcp_servers = [mcp.MCPServerHTTP(mcp_server_url)]
```

### `tools.py`
Contiene las herramientas base del agente:
- `end_call`: Finaliza la llamada
- `detected_answering_machine`: Detecta buzón de voz
- Otras herramientas específicas del agente

### `requirements.txt`
Incluye `livekit-agents[mcp]` para habilitar soporte MCP nativo

## Logs

El sistema genera logs cuando se configuran los servidores MCP:

```
🔌 Configuring MCP server: https://texef.app.n8n.cloud/mcp/4710b212-030c-4672-a648-f3533e6b7741
```

LiveKit Agents maneja internamente la conexión y carga de herramientas. Las herramientas MCP aparecerán automáticamente disponibles para el LLM.

## Manejo de Errores

Si el servidor MCP no está disponible:
- El agente continúa funcionando con las herramientas base
- Se registra una advertencia: `⚠️ MCP_SERVER_URL not set, MCP tools will not be loaded`
- Las herramientas MCP no estarán disponibles

Si hay problemas de conexión durante la ejecución:
- LiveKit Agents maneja automáticamente reintentos y errores
- Los errores se registran en los logs del agente
- El agente continúa funcionando con las herramientas disponibles

## Verificación

Para verificar que las herramientas MCP se cargaron correctamente:

1. Revisa los logs al iniciar el agente
2. Las herramientas MCP deberían aparecer listadas junto con las herramientas base
3. Durante una llamada, el LLM podrá mencionar y usar las herramientas disponibles

## Troubleshooting

### Error: "MCP_SERVER_URL environment variable is required"
**Solución**: Agrega `MCP_SERVER_URL` a tu archivo `.env.local`

### Error: "Failed to connect to MCP server"
**Posibles causas**:
- URL del servidor incorrecta
- Servidor MCP caído o no disponible
- Problemas de red/firewall

**Solución**: Verifica la URL y que el servidor esté activo

### Las herramientas MCP no aparecen
**Verificar**:
1. Logs del agente al iniciar
2. Variable de entorno configurada correctamente
3. El servidor MCP responde correctamente

## Comparación: Python vs Node.js

| Aspecto | Node.js | Python (LiveKit Agents) |
|---------|---------|-------------------------|
| SDK MCP | `@modelcontextprotocol/sdk` | Integrado en `livekit-agents[mcp]` |
| Configuración | Cliente custom con `SSEClientTransport` | `mcp.MCPServerHTTP(url)` (1 línea) |
| Carga de tools | Manual: `client.listTools()` → mapeo | Automático por LiveKit |
| Código necesario | ~100+ líneas (cliente + mapeo) | 3 líneas de configuración |
| Mantenimiento | Custom code a mantener | Manejado por LiveKit |

## ✅ Ventajas del Soporte Nativo de LiveKit

1. **Simplicidad extrema**: Solo 3 líneas de código para configurar MCP
2. **Sin código custom**: No necesitas implementar cliente ni wrappers
3. **Mantenido oficialmente**: LiveKit mantiene la integración
4. **Robusto**: Manejo automático de errores y reconexiones
5. **Múltiples servidores**: Puedes agregar varios servidores MCP fácilmente

## Documentación Adicional

- [LiveKit Agents - MCP Tools](https://docs.livekit.io/agents/build/tools/#model-context-protocol-mcp-)
- [Model Context Protocol](https://modelcontextprotocol.io/)
- [N8N MCP Server Setup](https://docs.n8n.io/advanced-ai/accessing-n8n-mcp-server/)

