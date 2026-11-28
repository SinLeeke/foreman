# Hooks de foreman para Antigravity (`agy`)

Registra `core/foreman/hook_antigravity.py` como hooks `PreToolUse` y `PostToolUse` de Antigravity para aplicar los límites de turnos (`turnos.py`) y la guarda de archivos asignados (`guarda.py`).

## Instalación

1. Copia `hooks.json` a la raíz de personalización de tu proyecto (`.agents/hooks.json`) o global (`~/.gemini/antigravity-cli/hooks.json`).
2. Reemplaza `../../../core/foreman/hook_antigravity.py` por la ruta absoluta a `core/foreman/hook_antigravity.py` (y, si en Windows `python` apunta al alias de Microsoft Store, usa la ruta completa a tu `python.exe`).

## Activación

Los hooks **no hacen nada** en sesiones normales del usuario. Solo se activan cuando el proceso fue lanzado con `FOREMAN_ROL` definida (`builder`, `scout` o `arquitecto`):

```powershell
$env:FOREMAN_ROL = "builder"
agy -p "ARCHIVOS: src/permitido.py`nEdita src/permitido.py." --model gemini-4-hydrogen-low
```

Opcionalmente puedes ajustar límites con las mismas variables que `turnos.py` (`CLAUDE_PLUGIN_OPTION_LIMITE_BUILDER`, `CLAUDE_PLUGIN_OPTION_EXTENSION`).
