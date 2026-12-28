import { useEffect, useState } from "react"
import { NavLink, Navigate } from "react-router"
import { toast } from "sonner"
import {
    ArrowLeftRight, Bookmark, Bell, Building2, CalendarClock, ChevronDown, ChevronRight,
    Edit, ExternalLink, Files, ListTodo, LogOut, Moon, PencilLine, Search, SlidersHorizontal,
    SmilePlus, Sun, SunMoon, User, Users, Users2,
} from "lucide-react"
import { siteUrl } from "@lib/site"
import useCurrentRavenUser from "@raven/lib/hooks/useCurrentRavenUser"
import { useTheme } from "@components/theme-provider"
import { useLogout } from "@hooks/useLogout"
import { useIsMobile } from "@hooks/use-mobile"
import { useIsPushNotificationEnabled } from "@hooks/fetchers/useIsPushNotificationEnabled"
import { ProfileRow } from "@components/features/profile/ProfileRow"
import { useUnreadReminderCount } from "@components/features/reminders/useReminders"
import { EditProfileDrawer } from "@components/features/profile/EditProfileDrawer"
import { PreferencesDrawer } from "@components/features/profile/PreferencesDrawer"
import { useScheduledMessagesCount } from "@components/features/schedule-send/useScheduledMessages"
import { ProfileImageMenu } from "@components/features/profile/ProfileImageMenu"
import { PageHeader } from "@components/layout/PageHeader"
import AppMobileFooter from "@components/features/header/AppMobileFooter"
import { getStatusIndicatorColor } from "@components/features/message/UserAvatar"
import { cn } from "@lib/utils"
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@components/ui/dropdown-menu"
import { Switch } from "@components/ui/switch"
import { AlertDialog, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle } from "@components/ui/alert-dialog"
import { Button } from "@components/ui/button"
import { getErrorMessage } from "@lib/frappe"
import { enablePush, disablePush, isPushEnabled } from "@lib/push"
import { FrappeError } from "frappe-react-sdk"
import _ from "@lib/translate"
import { Badge } from "@components/ui/badge"

interface ProfileLinks {
    user_profile?: string
    bio?: string
    is_admin?: boolean
    is_guest?: boolean
}

/**
 * Single consolidated Profile / You page for Chat (Raven) and Teams (Gameplan).
 * Every option from both original pages lives here; links into Gameplan's
 * original pages use full same-origin navigation so the shared Frappe session
 * carries over without a second profile screen.
 */
const Profile = () => {
    const { myProfile } = useCurrentRavenUser()
    const { theme, setTheme } = useTheme()
    const { logout, isLoggingOut } = useLogout()
    const isMobile = useIsMobile()
    const isPushAvailable = useIsPushNotificationEnabled()
    const unreadReminders = useUnreadReminderCount()
    const [editOpen, setEditOpen] = useState(false)
    const [prefsOpen, setPrefsOpen] = useState(false)
    const scheduledCount = useScheduledMessagesCount()
    const [confirmLogoutOpen, setConfirmLogoutOpen] = useState(false)
    const [gp, setGp] = useState<ProfileLinks>({})

    // Source of truth for "enabled on this device" is the stored FCM token (lib/push).
    const [pushOn, setPushOn] = useState<boolean>(() => isPushEnabled())

    // Teams profile extras (public profile slug, bio, admin/guest flags).
    useEffect(() => {
        fetch("/api/method/raven.api.teams.get_profile_links", { credentials: "include" })
            .then((r) => (r.ok ? r.json() : null))
            .then((d) => { if (d?.message) setGp(d.message) })
            .catch(() => { /* fall back to Raven-only profile */ })
    }, [])

    const go = (path: string) => { window.location.assign(path) }

    // Keep Raven's theme and Gameplan's theme storage in sync — one Appearance
    // control governs both apps (including "System Default").
    const applyTheme = (next: "light" | "dark" | "system") => {
        setTheme(next)
        try { window.localStorage.setItem("theme", next) } catch { /* ignore */ }
    }

    const togglePush = (next: boolean) => {
        if (next) {
            toast.promise(
                enablePush().then((granted) => {
                    if (!granted) { setPushOn(false); throw new Error(_("Permission denied for push notifications")) }
                    setPushOn(true)
                }),
                { loading: _("Enabling…"), success: _("Push notifications enabled"), error: (e: Error) => e.message },
            )
        } else {
            disablePush()
                .then(() => { setPushOn(false); toast.info(_("Push notifications disabled")) })
                .catch((e: unknown) => toast.error(_("There was an error"), { description: getErrorMessage(e as FrappeError) }))
        }
    }

    // Mobile/PWA-only page — desktop has the settings dialog instead. Redirect home if
    // somehow reached on desktop (e.g. direct URL). Checked after hooks to keep hook order.
    if (!isMobile) return <Navigate to="/" replace />

    const sectionLabel = (label: string) => (
        <div className="px-3 pt-3 pb-1 text-base font-medium text-ink-gray-5">{_(label)}</div>
    )

    return (
        <div className="flex h-dvh flex-col overflow-hidden">
            <PageHeader title={_("Profile")} />

            <div className="flex-1 overflow-y-auto p-2 space-y-2">
                {/* Identity card (avatar, status, bio) shared by both apps */}
                <div className="gap-1">
                    {myProfile && (
                        <div className="flex flex-col w-full items-center gap-3 px-4 py-4 text-left">
                            <ProfileImageMenu />
                            <div className="flex w-full min-w-0 flex-1 flex-col gap-1.5">
                                <span className="truncate text-4xl-semibold text-center text-ink-gray-9">{myProfile.full_name}</span>
                                {myProfile.availability_status && (
                                    <span className="flex items-center justify-center gap-1.5 text-base md:text-sm text-ink-gray-5">
                                        <span className={cn("size-2 shrink-0 rounded-full", getStatusIndicatorColor(myProfile.availability_status))} />
                                        <span className="truncate">{myProfile.availability_status}</span>
                                    </span>
                                )}
                                {myProfile.custom_status && (
                                    <p className="text-center text-lg md:text-sm text-ink-gray-6 break-words line-clamp-2">{myProfile.custom_status}</p>
                                )}
                                {gp.bio && <p className="text-center text-base text-ink-gray-6 break-words line-clamp-2">{gp.bio}</p>}
                            </div>
                            {gp.user_profile && (
                                <Button variant="ghost" size="sm" onClick={() => go(`/g/people/${encodeURIComponent(gp.user_profile || "")}`)}>
                                    {_("View profile")} <ExternalLink className="size-3.5" />
                                </Button>
                            )}
                        </div>
                    )}
                </div>

                {/* Workspace — Team page's Drafts / Bookmarks / Pages / Tasks / People,
                    plus Raven's Later / Scheduled / Search */}
                {sectionLabel("Workspace")}
                <div className="flex flex-col px-1 divide-y divide-outline-gray-1 rounded-lg overflow-hidden">
                    <ProfileRow icon={Search} label={_("Search")} onClick={() => go("/search")} chevron />
                    <ProfileRow icon={PencilLine} label={_("Drafts")} onClick={() => go("/g/drafts")} chevron />
                    <ProfileRow icon={Bookmark} label={_("Bookmarks")} onClick={() => go("/g/bookmarks")} chevron />
                    <ProfileRow icon={Files} label={_("Pages")} onClick={() => go("/g/pages")} chevron />
                    <ProfileRow icon={ListTodo} label={_("Tasks")} onClick={() => go("/g/tasks")} chevron />
                    <ProfileRow icon={Users2} label={_("People")} onClick={() => go("/g/people")} chevron />
                    <NavLink to="/later">
                        <ProfileRow
                            icon={Bookmark}
                            label={_("Later")}
                            trailing={
                                <span className="flex items-center gap-2">
                                    {unreadReminders > 0 && (
                                        <span className="h-4 min-w-4 px-1 flex items-center justify-center rounded-full bg-surface-red-6 text-ink-base dark:text-ink-red-1 text-[10px] leading-none">
                                            {unreadReminders > 9 ? "9+" : unreadReminders}
                                        </span>
                                    )}
                                    <ChevronRight className="size-4" />
                                </span>
                            }
                        />
                    </NavLink>
                    {scheduledCount > 0 && (
                        <NavLink to="/scheduled-messages">
                            <ProfileRow
                                icon={CalendarClock}
                                label={_("Scheduled messages")}
                                trailing={
                                    <span className="flex items-center gap-2">
                                        <Badge>{scheduledCount}</Badge>
                                        <ChevronRight className="size-4" />
                                    </span>
                                }
                            />
                        </NavLink>
                    )}
                </div>

                {/* Settings — the union of Raven Profile and Teams You/Settings */}
                {sectionLabel("Settings")}
                <div className="flex flex-col px-1 divide-y divide-outline-gray-1 rounded-lg overflow-hidden">
                    {/* One Appearance / Theme control shared with Gameplan */}
                    <DropdownMenu>
                        <DropdownMenuTrigger asChild>
                            <ProfileRow
                                icon={theme === "dark" ? Moon : theme === "system" ? SunMoon : Sun}
                                label={_("Appearance")}
                                trailing={
                                    <span className="flex items-center gap-1 text-base text-ink-gray-7">
                                        {theme === "dark" ? _("Dark") : theme === "system" ? _("System Default") : _("Light")}
                                        <ChevronDown className="size-4" />
                                    </span>
                                }
                            />
                        </DropdownMenuTrigger>
                        <DropdownMenuContent align="end" className="w-44">
                            <DropdownMenuItem onClick={() => applyTheme("light")}><Sun />{_("Light")}</DropdownMenuItem>
                            <DropdownMenuItem onClick={() => applyTheme("dark")}><Moon />{_("Dark")}</DropdownMenuItem>
                            <DropdownMenuItem onClick={() => applyTheme("system")}><SunMoon />{_("System Default")}</DropdownMenuItem>
                        </DropdownMenuContent>
                    </DropdownMenu>

                    <ProfileRow icon={User} label={_("Profile")} onClick={() => go("/g/settings/profile")} chevron />
                    <ProfileRow icon={Edit} label={_("Edit profile")} onClick={() => setEditOpen(true)} />
                    <ProfileRow icon={SlidersHorizontal} label={_("Preferences")} onClick={() => setPrefsOpen(true)} chevron />
                    <ProfileRow icon={SlidersHorizontal} label={_("Teams preferences")} onClick={() => go("/g/settings/preferences")} chevron />

                    {isPushAvailable && (
                        <ProfileRow
                            icon={Bell}
                            label={_("Push notifications")}
                            asLabel
                            trailing={<Switch size="md" checked={pushOn} onCheckedChange={togglePush} />}
                        />
                    )}
                    <ProfileRow icon={Bell} label={_("Notifications")} onClick={() => go("/g/settings/notifications")} chevron />
                    {!gp.is_guest && (
                        <ProfileRow icon={Building2} label={_("Communities")} onClick={() => go("/g/settings/communities")} chevron />
                    )}
                    {gp.is_admin && (
                        <>
                            <ProfileRow icon={SmilePlus} label={_("Emojis")} onClick={() => go("/g/settings/emojis")} chevron />
                            <ProfileRow icon={Users} label={_("Users")} onClick={() => go("/g/settings/users")} chevron />
                        </>
                    )}
                </div>

                <div className="px-1 pt-2 space-y-1">
                    {import.meta.env.VITE_NATIVE && (
                        <ProfileRow icon={ArrowLeftRight} label={_("Switch site")} onClick={() => import("../../native/session").then((m) => m.switchSite())} className="rounded-lg" />
                    )}
                    <ProfileRow icon={LogOut} label={_("Log out")} destructive onClick={() => setConfirmLogoutOpen(true)} className="rounded-lg" />
                </div>

                <div className="px-4 pt-8 pb-16 text-center w-full flex items-center justify-center flex-col gap-2">
                    <span className="text-base text-ink-gray-4">Raven <span className="font-numeric">v{window?.frappe?.boot.versions.raven}</span></span>
                    <img src={siteUrl("/assets/frappe/images/frappe-comp-logo.svg")} alt="Frappe" className="h-5 w-auto dark:invert" />
                </div>
            </div>

            <EditProfileDrawer open={editOpen} onOpenChange={setEditOpen} />
            <PreferencesDrawer open={prefsOpen} onOpenChange={setPrefsOpen} />

            <AlertDialog open={confirmLogoutOpen} onOpenChange={setConfirmLogoutOpen}>
                <AlertDialogContent>
                    <AlertDialogHeader>
                        <AlertDialogTitle className="text-xl font-semibold">
                            {_("Log out of your account?")}
                        </AlertDialogTitle>
                        <AlertDialogDescription className="sr-only">
                            {_("Are you sure you want to log out of your account?")}
                        </AlertDialogDescription>
                    </AlertDialogHeader>
                    <AlertDialogFooter>
                        <AlertDialogCancel disabled={isLoggingOut}>{_("Cancel")}</AlertDialogCancel>
                        <Button type="button" variant="solid" theme="red" size="md" loading={isLoggingOut} loadingText={_("Logging out…")} onClick={logout}>
                            {_("Log out")}
                        </Button>
                    </AlertDialogFooter>
                </AlertDialogContent>
            </AlertDialog>
            <AppMobileFooter />
        </div>
    )
}

export default Profile
