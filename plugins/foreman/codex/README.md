# Hooks de Foreman para Codex

1. Copia `hooks.json` a `.codex/hooks.json` de un proyecto de confianza o a `$CODEX_HOME/hooks.json`. Si ya existe, agrega los manejadores a sus grupos. Sustituye `RUTA_ABSOLUTA_FOREMAN` por la ruta al repositorio de Foreman, con barras `/`, y usa el ejecutable de Python local.
2. Abre `/hooks` en Codex y confía en los dos manejadores. En Codex CLI 0.172.0, la función `hooks` está habilitada por defecto.
3. Lanza el proceso del agente con `FOREMAN_ROL=builder` (o `scout` o `arquitecto`). Incluye `ARCHIVOS: ruta1, ruta2` en una línea del primer mensaje y conserva el transcript de la sesión.

Cada llamada cubierta por `PreToolUse` consume un turno. La guarda revisa `apply_patch`. Las escrituras por shell siguen sujetas a la regla del agente, igual que en Claude Code.
