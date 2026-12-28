import { useState } from "react"
import { CheckSquare } from "lucide-react"
import { Button } from "@components/ui/button"
import {
    Dialog,
    DialogContent,
    DialogDescription,
    DialogHeader,
    DialogTitle,
    DialogTrigger,
} from "@components/ui/dialog"
import {
    Tooltip,
    TooltipContent,
    TooltipTrigger,
} from "@components/ui/tooltip"
import { Drawer, DrawerContent, DrawerDescription, DrawerTitle } from "@components/ui/drawer"
import { useIsMobile } from "@hooks/use-mobile"
import _ from "@lib/translate"

const call = async (method: string, args: Record<string, unknown>) => {
    const res = await fetch(`/api/method/${method}`, {
        method: "POST",
        credentials: "include",
        headers: {
            "Content-Type": "application/json",
            "X-Frappe-CSRF-Token": (window as unknown as { csrf_token?: string }).csrf_token || "",
        },
        body: JSON.stringify(args),
    })
    const payload = await res.json().catch(() => ({}))
    if (!res.ok || payload.exc_type) throw new Error(payload.exception || _("Could not create task"))
    return payload.message
}

interface CreateTaskDialogProps {
    channelID: string
    open?: boolean
    onOpenChange?: (open: boolean) => void
    hideTrigger?: boolean
}

const CreateTaskForm = ({ channelID, onClose }: { channelID: string; onClose: () => void }) => {
    const [title, setTitle] = useState("")
    const [description, setDescription] = useState("")
    const [assignee, setAssignee] = useState("")
    const [dueDate, setDueDate] = useState("")
    const [priority, setPriority] = useState("Medium")
    const [saving, setSaving] = useState(false)
    const [error, setError] = useState("")

    const submit = async (e: React.FormEvent) => {
        e.preventDefault()
        if (!title.trim()) return
        setSaving(true)
        setError("")
        try {
            await call("raven.api.teams.create_task", {
                project: channelID,
                title: title.trim(),
                description: description.trim(),
                task_assignee: assignee.trim() || null,
                task_due_date: dueDate || null,
                task_priority: priority,
            })
            onClose()
        } catch (err) {
            setError(err instanceof Error ? err.message : _("Could not create task"))
        } finally {
            setSaving(false)
        }
    }

    return (
        <form onSubmit={submit} className="flex flex-col gap-3 pt-2">
            <input
                className="h-9 w-full rounded-md border border-outline-gray-2 bg-surface-white px-3 text-sm outline-none focus:border-outline-gray-4"
                placeholder={_("Task title")}
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                required
                autoFocus
            />
            <textarea
                className="w-full rounded-md border border-outline-gray-2 bg-surface-white px-3 py-2 text-sm outline-none focus:border-outline-gray-4"
                placeholder={_("Description (optional)")}
                rows={3}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
            />
            <div className="flex flex-wrap gap-2">
                <input
                    className="h-9 min-w-40 flex-1 rounded-md border border-outline-gray-2 bg-surface-white px-3 text-sm outline-none focus:border-outline-gray-4"
                    placeholder={_("Assignee (email, optional)")}
                    value={assignee}
                    onChange={(e) => setAssignee(e.target.value)}
                />
                <input
                    type="date"
                    className="h-9 rounded-md border border-outline-gray-2 bg-surface-white px-3 text-sm outline-none focus:border-outline-gray-4"
                    value={dueDate}
                    onChange={(e) => setDueDate(e.target.value)}
                />
                <select
                    className="h-9 rounded-md border border-outline-gray-2 bg-surface-white px-3 text-sm outline-none focus:border-outline-gray-4"
                    value={priority}
                    onChange={(e) => setPriority(e.target.value)}
                >
                    {["Low", "Medium", "High", "Urgent"].map((p) => (
                        <option key={p} value={p}>{p}</option>
                    ))}
                </select>
            </div>
            {error && <div className="text-xs text-red-600">{error}</div>}
            <div className="flex justify-end">
                <Button type="submit" variant="solid" loading={saving} disabled={!title.trim()}>
                    {_("Create Task")}
                </Button>
            </div>
        </form>
    )
}

export const CreateTaskDialog = ({ channelID, open, onOpenChange, hideTrigger }: CreateTaskDialogProps) => {
    const [internalOpen, setInternalOpen] = useState(false)
    const isOpen = open ?? internalOpen
    const setOpen = onOpenChange ?? setInternalOpen
    const isMobile = useIsMobile()

    if (isMobile) {
        return (
            <Drawer open={isOpen} onOpenChange={setOpen}>
                <DrawerContent>
                    <div className="max-h-[85vh] overflow-y-auto px-4 pb-4">
                        <DrawerTitle className="pt-1 text-left text-2xl-semibold">{_("Create Task")}</DrawerTitle>
                        <DrawerDescription className="sr-only">{_("Add a task to this channel.")}</DrawerDescription>
                        <CreateTaskForm channelID={channelID} onClose={() => setOpen(false)} />
                    </div>
                </DrawerContent>
            </Drawer>
        )
    }

    return (
        <Dialog open={isOpen} onOpenChange={setOpen}>
            {!hideTrigger && (
                <Tooltip>
                    <TooltipTrigger asChild>
                        <DialogTrigger asChild>
                            <Button variant="ghost" size="sm" isIconButton aria-label={_("Create a task")}>
                                <CheckSquare />
                            </Button>
                        </DialogTrigger>
                    </TooltipTrigger>
                    <TooltipContent side="top">{_("Create a task")}</TooltipContent>
                </Tooltip>
            )}
            <DialogContent>
                <DialogHeader>
                    <DialogTitle>{_("Create Task")}</DialogTitle>
                    <DialogDescription className="sr-only">{_("Add a task to this channel.")}</DialogDescription>
                </DialogHeader>
                <CreateTaskForm channelID={channelID} onClose={() => setOpen(false)} />
            </DialogContent>
        </Dialog>
    )
}

export default CreateTaskDialog
