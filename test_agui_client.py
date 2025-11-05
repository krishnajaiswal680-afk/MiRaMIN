import requests
import json

url = "http://localhost:8001"
payload = {
    "thread_id": "test-thread",
    "run_id": "test-run",
    "messages": [
        {
            "id": "msg1",
            "role": "user",
            "content": "What's the status of flight 6E 215 on 2024-06-23?"
        }
    ],
    "tools": [],
    "context": []
}

response = requests.post(url, json=payload, stream=True, headers={"Accept": "text/event-stream"})

for line in response.iter_lines():
    if line:
        print(line.decode('utf-8'))