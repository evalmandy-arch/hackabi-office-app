import os

R = os.path.join(os.environ.get("BENCH_DIR", "/home/frappe/frappe-bench"), "apps/raven")

p = f"{R}/raven/api/chat_stream.py"
s = open(p).read()
if "message.task_description" not in s:
    s = s.replace("\t\tmessage.is_task,\n", "\t\tmessage.is_task,\n\t\tmessage.task_description,\n", 1)
    open(p, "w").write(s)
    print("chat_stream.py: added task_description")

p = f"{R}/packages/types/common/Message.ts"
s = open(p).read()
if "task_description?:" not in s:
    s = s.replace("    is_task?: 1 | 0\n", "    is_task?: 1 | 0\n    task_description?: string\n", 1)
    open(p, "w").write(s)
    print("Message.ts: added task_description")
