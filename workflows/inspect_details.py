import json

with open("workflows/z_image_api.json", "r", encoding="utf-8") as f:
    workflow = json.load(f)

for node_id in ["57:27", "57:3", "9"]:
    node = workflow[node_id]

    print(f"\n--- NODE {node_id}: {node['class_type']} ---")

    for key, value in node.get("inputs", {}).items():
        print(f"{key}: {value}")
    