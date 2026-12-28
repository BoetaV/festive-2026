"use client"

import { useState } from "react"
import useSWR from "swr"
import { toast } from "sonner"
import { AlertTriangleIcon, LockOpenIcon, ShieldCheckIcon } from "lucide-react"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from "@/components/ui/dialog"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Field, NativeSelect } from "@/components/form-controls"
import { api, qs } from "@/lib/api"
import { hasRole, useAuth } from "@/lib/auth"
import { fmtDate, fmtDateTime, fmtNum } from "@/lib/format"
import type { Meta, SignoffRow, SignoffStatus } from "@/lib/types"
import { cn } from "@/lib/utils"

function ReopenDialog({ row, reportDate, onClose, onDone }: {
  row: SignoffRow | null
  reportDate: string
  onClose: () => void
  onDone: () => void
}) {
  const [reason, setReason] = useState("")
  const [busy, setBusy] = useState(false)
  const close = () => { setReason(""); onClose() }

  async function submit() {
    if (!row) return
    setBusy(true)
    try {
      await api("/api/signoff/reopen", { method: "POST", json: { district: row.district, report_date: reportDate, reason } })
      toast.success(`${row.district} is reopened for corrections. The district must confirm again.`)
      onDone()
      close()
    } catch (e) {
      toast.error((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Dialog open={!!row} onOpenChange={(o) => !o && close()}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Reopen {row?.district}?</DialogTitle>
          <DialogDescription>
            {row?.district}&apos;s data for {fmtDate(reportDate, { dateStyle: "long" })} was confirmed by {row?.confirmed_by} with{" "}
            {fmtNum(row?.confirmed_births)} births. Reopening lets the district correct it; they must then confirm again.
            The reason is kept in the audit log.
          </DialogDescription>
        </DialogHeader>
        <Field label="District's reason for reopening" hint="At least 10 characters.">
          <textarea
            className="min-h-24 w-full rounded-lg border border-input bg-transparent p-2.5 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
            value={reason} maxLength={1000} onChange={(e) => setReason(e.target.value)}
          />
        </Field>
        <DialogFooter>
          <Button variant="outline" onClick={close}>Cancel</Button>
          <Button onClick={submit} disabled={busy || reason.trim().length < 10}>
            <LockOpenIcon /> {busy ? "Reopening…" : "Reopen"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

/**
 * Sign-off status per district for one reporting day: confirmed or not, totals at confirmation versus
 * now, and after the deadline the districts that have not confirmed (the exception report).
 */
export function SignoffStatusCard({ meta }: { meta?: Meta }) {
  const { user } = useAuth()
  const dates = meta?.report_dates ?? []
  const [picked, setPicked] = useState("")
  const day = picked || dates[dates.length - 1] || ""
  const { data, mutate } = useSWR<SignoffStatus>(day ? `/api/signoff${qs({ report_date: day })}` : null, { refreshInterval: 60_000 })
  const [reopen, setReopen] = useState<SignoffRow | null>(null)
  const canReopen = hasRole(user, "province", "superuser") && !user?.data_locked
  const overdue = data?.districts.filter((d) => d.overdue) ?? []
  const changed = data?.districts.filter((d) => d.changed_since_confirmation) ?? []

  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <CardTitle className="flex items-center gap-2"><ShieldCheckIcon className="size-4" /> District sign-off</CardTitle>
            <CardDescription>
              Districts confirm each day&apos;s data as complete. Deadline: {data ? fmtDateTime(data.deadline) : "–"}.
            </CardDescription>
          </div>
          <div className="flex items-center gap-2">
            {data && (
              <Badge variant={data.confirmed_count === data.total ? "default" : "secondary"} className="text-sm">
                {data.confirmed_count} of {data.total} confirmed
              </Badge>
            )}
            {dates.length > 1 && (
              <NativeSelect aria-label="Reporting day" value={day} className="w-44"
                options={dates.map((d) => ({ value: d, label: fmtDate(d, { dateStyle: "long" }) }))}
                onChange={(e) => setPicked(e.target.value)} />
            )}
          </div>
        </div>
      </CardHeader>
      <CardContent className="grid gap-3">
        {overdue.length > 0 && (
          <div className="flex items-start gap-2 rounded-lg border border-destructive/40 bg-destructive/5 p-3 text-destructive">
            <AlertTriangleIcon className="mt-0.5 size-4 shrink-0" />
            <span>
              <strong>Exception:</strong> {overdue.length} of {data?.total} district{overdue.length === 1 ? " has" : "s have"} not
              confirmed by the deadline: {overdue.map((d) => d.district).join(", ")}. Please follow up.
            </span>
          </div>
        )}
        {changed.length > 0 && (
          <div className="flex items-start gap-2 rounded-lg border border-destructive/40 bg-destructive/5 p-3 text-destructive">
            <AlertTriangleIcon className="mt-0.5 size-4 shrink-0" />
            <span>
              <strong>Changed since confirmation:</strong> {changed.map((d) => `${d.district} (${fmtNum(d.confirmed_births)} → ${fmtNum(d.current_births)} births)`).join(", ")}.
            </span>
          </div>
        )}
        <div className="overflow-x-auto">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>District</TableHead><TableHead>Status</TableHead><TableHead>Confirmed by</TableHead>
                <TableHead className="text-right">Births confirmed</TableHead><TableHead className="text-right">Births now</TableHead>
                {canReopen && <TableHead />}
              </TableRow>
            </TableHeader>
            <TableBody>
              {data?.districts.map((d) => (
                <TableRow key={d.district} className={cn(d.overdue && "bg-destructive/5")}>
                  <TableCell className="font-medium">
                    {d.district}
                    {d.history.map((h) => (
                      <div key={h.id} className="max-w-xs text-xs font-normal whitespace-normal text-muted-foreground">
                        Reopened {fmtDateTime(h.reopened_at)} by {h.reopened_by}: {h.reopen_reason}
                      </div>
                    ))}
                  </TableCell>
                  <TableCell>
                    {d.confirmed ? <Badge>Confirmed</Badge>
                      : d.overdue ? <Badge variant="destructive">Not confirmed – overdue</Badge>
                      : <Badge variant="secondary">Not confirmed</Badge>}
                  </TableCell>
                  <TableCell className="text-sm">
                    {d.confirmed ? <><div>{d.confirmed_by}</div><div className="text-xs text-muted-foreground">{fmtDateTime(d.confirmed_at)}</div></> : "–"}
                  </TableCell>
                  <TableCell className="text-right tabular-nums">{fmtNum(d.confirmed_births)}</TableCell>
                  <TableCell className={cn("text-right tabular-nums", d.changed_since_confirmation && "font-bold text-destructive")}>
                    {fmtNum(d.current_births)}
                  </TableCell>
                  {canReopen && (
                    <TableCell className="text-right">
                      {d.confirmed && <Button variant="outline" size="sm" onClick={() => setReopen(d)}><LockOpenIcon /> Reopen</Button>}
                    </TableCell>
                  )}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </CardContent>
      <ReopenDialog row={reopen} reportDate={day} onClose={() => setReopen(null)} onDone={() => mutate()} />
    </Card>
  )
}
