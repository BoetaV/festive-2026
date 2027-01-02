"use client"

import { useState } from "react"
import useSWR from "swr"
import { toast } from "sonner"
import { ShieldCheckIcon } from "lucide-react"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from "@/components/ui/dialog"
import { Field, NativeSelect } from "@/components/form-controls"
import { api, qs } from "@/lib/api"
import { fmtDate, fmtNum } from "@/lib/format"
import type { Meta, SignoffStatus, User } from "@/lib/types"

const NO_CHECKS = { checked_duplicates: false, verified_complete: false, true_reflection: false }

/** A district declares a reporting day's data complete. Saving locks that district-day. */
export function ConfirmDialog({ open, onClose, meta, user, onDone }: {
  open: boolean
  onClose: () => void
  meta?: Meta
  user: User
  onDone: () => void
}) {
  const dates = meta?.capture_report_dates ?? meta?.report_dates ?? []
  const [reportDate, setReportDate] = useState(dates[dates.length - 1] ?? "")
  const [district, setDistrict] = useState(user.role === "admin" ? (user.district ?? "") : "")
  const [checks, setChecks] = useState(NO_CHECKS)
  const [busy, setBusy] = useState(false)
  const day = reportDate || dates[dates.length - 1] || ""

  const { data: status } = useSWR<SignoffStatus>(open && day ? `/api/signoff${qs({ report_date: day })}` : null)
  const row = status?.districts.find((d) => d.district === district)
  const ready = !!district && !!day && Object.values(checks).every(Boolean) && !row?.confirmed

  function close() {
    setChecks(NO_CHECKS)
    onClose()
  }

  async function submit() {
    setBusy(true)
    try {
      await api("/api/signoff/confirm", { method: "POST", json: { report_date: day, district, ...checks } })
      toast.success(`${district}'s data for ${fmtDate(day, { dateStyle: "long" })} is confirmed and locked.`)
      onDone()
      close()
    } catch (e) {
      toast.error((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const tick = (key: keyof typeof NO_CHECKS, label: string) => (
    <label className="flex items-start gap-2.5 rounded-md border p-3">
      <Checkbox className="mt-0.5" checked={checks[key]} onCheckedChange={(v) => setChecks((c) => ({ ...c, [key]: !!v }))} />
      <span>{label}</span>
    </label>
  )

  return (
    <Dialog open={open} onOpenChange={(o) => !o && close()}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2"><ShieldCheckIcon className="size-4" /> Confirm data as complete</DialogTitle>
          <DialogDescription>
            Once confirmed, nobody can capture, edit or delete this district&apos;s records for the day. Only Province
            can reopen it, on request with a reason.
          </DialogDescription>
        </DialogHeader>

        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Reporting day">
            <NativeSelect value={day} options={dates.map((d) => ({ value: d, label: fmtDate(d, { dateStyle: "long" }) }))}
              onChange={(e) => setReportDate(e.target.value)} />
          </Field>
          <Field label="District">
            {user.role === "admin" ? (
              <NativeSelect value={district} options={[district]} disabled onChange={() => {}} />
            ) : (
              <NativeSelect value={district} placeholder="Choose district" options={meta?.districts ?? []}
                onChange={(e) => setDistrict(e.target.value)} />
            )}
          </Field>
        </div>

        {row && (
          <p className="rounded-md bg-muted/60 p-3">
            {row.confirmed
              ? <>Already confirmed by {row.confirmed_by}. Ask Province to reopen it if a correction is needed.</>
              : <>You are confirming <strong>{fmtNum(row.current_births)} births</strong> from {fmtNum(row.current_deliveries)} deliveries
                and {fmtNum(row.current_nil_reports)} NIL reports.</>}
          </p>
        )}

        <div className="grid gap-2">
          {tick("checked_duplicates", "I have checked the data for duplicates.")}
          {tick("verified_complete", "I have verified all records for completeness.")}
          {tick("true_reflection", `I confirm that this is a true reflection of ${district || "the district"}'s data.`)}
        </div>

        <DialogFooter>
          <Button variant="outline" onClick={close}>Cancel</Button>
          <Button onClick={submit} disabled={!ready || busy}>{busy ? "Confirming…" : "Confirm and lock"}</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
