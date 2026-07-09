from pathlib import Path

p = Path("src/simulation/createSimulationStore.js")
text = p.read_text(encoding="utf-8")
start = text.index("// 18 racks")
end = text.index("function createPlaceholderFrame")
static_block = text[start:end]
static_block = static_block.replace(
    "function createPlaceholderDashboard()",
    "export function createPlaceholderDashboard()",
)
static_block = static_block.replace(
    "function createStaticWarehouse()",
    "export function createStaticWarehouse()",
)
static_block = static_block.replace(
    "function createStaticRacks()",
    "export function createStaticRacks()",
)
header = (
    "/** Bootstrap warehouse layout + placeholder dashboard for pre-backend paint.\n"
    " *  Must stay aligned with backend/simulation/layout.py (canonical geometry).\n"
    " */\n"
)
Path("src/simulation/staticWarehouse.js").write_text(header + static_block, encoding="utf-8")
new_store = (
    text[:start]
    + "import { createPlaceholderDashboard } from './staticWarehouse.js';\n\n"
    + text[end:]
)
p.write_text(new_store, encoding="utf-8")
print("ok", len(static_block.splitlines()), "lines extracted")
