"""Wire Tasks into Raven's native channel/message surfaces (no new page)."""

import os

R = os.path.join(os.environ.get("BENCH_DIR", "/home/frappe/frappe-bench"), "apps/raven")

# 1. chat_stream.py: include merged task fields in stream/batch payload
p = f"{R}/raven/api/chat_stream.py"
s = open(p).read()
anchor = "\t\tmessage.links,\n\t\tmessage.json,\n"
assert anchor in s
if "message.is_task" not in s:
    s = s.replace(anchor, anchor + """\t\tmessage.is_task,
\t\tmessage.task_status,
\t\tmessage.task_assignee,
\t\tmessage.task_due_date,
\t\tmessage.task_priority,
\t\tmessage.ho_tags,
\t\tmessage.is_bookmarked,
\t\tmessage.is_discussion,
\t\tmessage.is_page,
""", 1)
    open(p, "w").write(s)
    print("patched chat_stream.py")

# 2. Message.ts: extend BaseMessage
p = f"{R}/packages/types/common/Message.ts"
s = open(p).read()
anchor = "    poll_id?: string\n"
assert anchor in s
if "is_task?:" not in s:
    s = s.replace(anchor, anchor + """    /** Merged Teams task/discussion/page fields */
    is_task?: 1 | 0
    task_status?: string
    task_assignee?: string
    task_due_date?: string
    task_priority?: string
    ho_tags?: string
    is_bookmarked?: 1 | 0
    is_discussion?: 1 | 0
    is_page?: 1 | 0
""", 1)
    open(p, "w").write(s)
    print("patched Message.ts")

# 3. MessageContent.tsx: dispatch task card
p = f"{R}/apps/web/src/components/features/message/renderers/MessageContent.tsx"
s = open(p).read()
anchor = 'import { PollMessageContent } from "./PollMessageContent"\n'
assert anchor in s
if "TaskMessageContent" not in s:
    s = s.replace(anchor, anchor + 'import { TaskMessageContent } from "./TaskMessageContent"\n', 1)
old = '            {message.message_type === "Poll" ? (\n                <PollMessageContent message={message} interactive={interactivePoll} />\n            ) : messageFile ? ('
new = '            {message.is_task === 1 ? (\n                <TaskMessageContent message={message} />\n            ) : message.message_type === "Poll" ? (\n                <PollMessageContent message={message} interactive={interactivePoll} />\n            ) : messageFile ? ('
assert old in s
s = s.replace(old, new, 1)
open(p, "w").write(s)
print("patched MessageContent.tsx")

# 4. ChatInput.tsx: add CreateTaskDialog next to CreatePollDialog
p = f"{R}/apps/web/src/components/features/ChatInput/ChatInput.tsx"
s = open(p).read()
anchor = 'import { CreatePollDialog } from "./CreatePollDialog"\n'
assert anchor in s
if "CreateTaskDialog" not in s:
    s = s.replace(anchor, anchor + 'import { CreateTaskDialog } from "./CreateTaskDialog"\n', 1)
    s = s.replace('                                    <CreatePollDialog channelID={channelID} />\n',
                  '                                    <CreatePollDialog channelID={channelID} />\n                                    <CreateTaskDialog channelID={channelID} />\n', 1)
    open(p, "w").write(s)
    print("patched ChatInput.tsx")

# 5. MobileComposerActions.tsx: add Task tile + dialog
p = f"{R}/apps/web/src/components/features/ChatInput/MobileComposerActions.tsx"
s = open(p).read()
if "CreateTaskDialog" not in s:
    s = s.replace('import { CreatePollDialog } from "./CreatePollDialog"\n',
                  'import { CreatePollDialog } from "./CreatePollDialog"\nimport { CreateTaskDialog } from "./CreateTaskDialog"\n', 1)
    assert "ChartBar" in s
    s = s.replace("ChartBar,", "ChartBar, CheckSquare,", 1)
    s = s.replace("    const [pollOpen, setPollOpen] = useState(false)\n",
                  "    const [pollOpen, setPollOpen] = useState(false)\n    const [taskOpen, setTaskOpen] = useState(false)\n", 1)
    s = s.replace('        { icon: ChartBar, label: _("Poll"), onSelect: () => setPollOpen(true) },\n',
                  '        { icon: ChartBar, label: _("Poll"), onSelect: () => setPollOpen(true) },\n        { icon: CheckSquare, label: _("Task"), onSelect: () => setTaskOpen(true) },\n', 1)
    s = s.replace('            <CreatePollDialog channelID={channelID} open={pollOpen} onOpenChange={setPollOpen} hideTrigger />\n',
                  '            <CreatePollDialog channelID={channelID} open={pollOpen} onOpenChange={setPollOpen} hideTrigger />\n            <CreateTaskDialog channelID={channelID} open={taskOpen} onOpenChange={setTaskOpen} hideTrigger />\n', 1)
    open(p, "w").write(s)
    print("patched MobileComposerActions.tsx")
