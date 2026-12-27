
import json

with open("workflows/z_image_api.json", "r", encoding="utf-8") as f:
    workflow = json.load(f)

for node_id, node in workflow.items():
    print(f"{node_id}: {node.get('class_type')}")
