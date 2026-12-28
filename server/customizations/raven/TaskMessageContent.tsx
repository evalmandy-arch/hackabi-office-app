import { useState } from "react"
import { Bookmark, Calendar, Check, Circle, Flag, User } from "lucide-react"
import { Message } from "@raven/types/common/Message"
import { Badge } from "@components/ui/badge"
import { cn } from "@lib/utils"
import _ from "@lib/translate"

/**
 * Task card rendered inside Raven's native channel/message stream.
 * A task is a normal Raven Message with `is_task = 1` and the merged Teams
 * task fields, so it streams, reacts, replies and searches like any other
 * message — with a checkbox and task metadata instead of a plain text bubble.
 */
export const TaskMessageContent = ({ message }: { message: Message }) => {
    // Raven publishes no field-level realtime event for task metadata, so the
    // card owns its optimistic state after a toggle (a reload reads fresh DB state).
    const [status, setStatus] = useState<string>(message.task_status || "Open")
    const [bookmarked, setBookmarked] = useState<boolean>(!!message.is_bookmarked)
    const [busy, setBusy] = useState(false)

    const call = async (method: string, args: Record<string, unknown>) => {
        setBusy(true)
        try {
            const res = await fetch(`/api/method/${method}`, {
                method: "POST",
                credentials: "include",
                headers: {
                    "Content-Type": "application/json",
                    "X-Frappe-CSRF-Token": (window as unknown as { csrf_token?: string }).csrf_token || "",
                },
                body: JSON.stringify(args),
            })
            if (!res.ok) return
            return await res.json()
        } finally {
            setBusy(false)
        }
    }

    const toggleDone = async () => {
        const next = status === "Done" ? "Open" : "Done"
        setStatus(next)
        await call("raven.api.teams.update_task", { task: message.name, task_status: next })
    }

    const toggleBookmark = async () => {
        const next = !bookmarked
        setBookmarked(next)
        await call("raven.api.teams.toggle_bookmark", { message: message.name, value: next ? 1 : 0 })
    }

    // Raven derives `content` from `text`, so task descriptions live in the
    // dedicated `task_description` field (not overwritten on save).
    const description = (message.task_description || "").replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim()

    return (
        <div
            className={cn(
                "flex max-w-xl flex-col gap-2 rounded-xl border border-outline-gray-2 bg-surface-white px-3 py-2.5 shadow-xs",
                status === "Done" && "opacity-70",
            )}
        >
            <div className="flex items-start gap-2.5">
                <button
                    type="button"
                    disabled={busy}
                    onClick={toggleDone}
                    aria-label={status === "Done" ? _("Reopen task") : _("Mark task done")}
                    className="mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-md border border-outline-gray-3 text-ink-gray-6 hover:border-outline-gray-4"
                >
                    {status === "Done" ? <Check className="size-3.5 text-ink-gray-9" /> : null}
                </button>
                <div className="min-w-0 flex-1">
                    <div className={cn("text-sm font-medium text-ink-gray-9", status === "Done" && "line-through")}>
                        {message.text}
                    </div>
                    {description && <div className="mt-1 text-xs text-ink-gray-6">{description}</div>}
                </div>
                <button
                    type="button"
                    disabled={busy}
                    onClick={toggleBookmark}
                    aria-label={bookmarked ? _("Remove bookmark") : _("Bookmark task")}
                    className="rounded p-1 text-ink-gray-5 hover:bg-surface-gray-2"
                >
                    <Bookmark className={cn("size-4", bookmarked && "fill-ink-gray-8 text-ink-gray-8")} />
                </button>
            </div>
            <div className="flex flex-wrap items-center gap-1.5 pl-7">
                <Badge variant="subtle" className="text-[11px]">
                    <Circle className="mr-1 size-3" />
                    {status}
                </Badge>
                {message.task_priority && message.task_priority !== "Medium" && (
                    <Badge variant="subtle" className="text-[11px]">
                        <Flag className="mr-1 size-3" />
                        {message.task_priority}
                    </Badge>
                )}
                {message.task_assignee && (
                    <Badge variant="subtle" className="text-[11px]">
                        <User className="mr-1 size-3" />
                        {message.task_assignee}
                    </Badge>
                )}
                {message.task_due_date && (
                    <Badge variant="subtle" className="text-[11px]">
                        <Calendar className="mr-1 size-3" />
                        {message.task_due_date}
                    </Badge>
                )}
                {message.ho_tags && <Badge variant="subtle" className="text-[11px]">{message.ho_tags}</Badge>}
            </div>
        </div>
    )
}

export default TaskMessageContent
