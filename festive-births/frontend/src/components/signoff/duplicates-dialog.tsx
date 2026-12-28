"use client"

import Link from "next/link"
import useSWR from "swr"
import { ExternalLinkIcon } from "lucide-react"
import { Badge } from "@/components/ui/badge"
import { buttonVariants } from "@/components/ui/button"
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { qs } from "@/lib/api"
import { fmtDate, fmtDateTime } from "@/lib/format"
import type { DuplicateGroup, DuplicatePoint } from "@/lib/types"
import { cn } from "@/lib/utils"

/** Cells that differ from the first record of the group are highlighted, so near-copies stand out. */
function Cell({ point, differs, children }: { point: DuplicatePoint; differs: DuplicatePoint[]; children: React.ReactNode }) {
  return (
    <TableCell className={cn(differs.includes(point) && "bg-gold/25 font-semibold")}>{children}</TableCell>
  )
}

export function DuplicatesDialog({ open, onClose, reportDate }: { open: boolean; onClose: () => void; reportDate: string }) {
  const { data, isLoading } = useSWR<DuplicateGroup[]>(
    open ? `/api/deliveries/duplicates${qs({ report_date: reportDate })}` : null,
    { revalidateOnFocus: true },
  )

  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-4xl">
        <DialogHeader>
          <DialogTitle>Potential duplicates{reportDate && ` · ${fmtDate(reportDate, { dateStyle: "long" })}`}</DialogTitle>
          <DialogDescription>
            Birth records from the same facility on the same day where at least 4 of these match: mother&apos;s
            name, surname, date of birth, babies (sex and weight within 100 g) and delivery time (within 60
            minutes). Highlighted cells differ from the first record. Open the wrong record and delete it.
          </DialogDescription>
        </DialogHeader>

        {isLoading && <p className="py-6 text-center text-muted-foreground">Checking…</p>}
        {data?.length === 0 && (
          <p className="rounded-lg border border-primary/30 bg-primary/5 p-4 text-center">
            No potential duplicates found in your records.
          </p>
        )}
        {data && data.length > 0 && (
          <p className="font-semibold">{data.length} group{data.length === 1 ? "" : "s"} of potential duplicates</p>
        )}

        {data?.map((g) => (
          <div key={`${g.facility}-${g.report_date}-${g.records[0].id}`} className="grid gap-2 rounded-lg border p-3">
            <div className="flex flex-wrap items-center gap-2">
              <strong>{g.facility}</strong>
              <span className="text-xs text-muted-foreground">{g.district} · {fmtDate(g.report_date)}</span>
              <Badge variant="destructive">{g.records.length} records</Badge>
            </div>
            <div className="overflow-x-auto">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Time</TableHead><TableHead>Name</TableHead><TableHead>Surname</TableHead>
                    <TableHead>Date of birth</TableHead><TableHead>Babies</TableHead>
                    <TableHead>Captured</TableHead><TableHead />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {g.records.map((r) => (
                    <TableRow key={r.id}>
                      <Cell point="time" differs={r.differs}>{r.delivery_time?.slice(0, 5) ?? "–"}</Cell>
                      <Cell point="name" differs={r.differs}>{r.mother_name ?? "–"}</Cell>
                      <Cell point="surname" differs={r.differs}>{r.mother_surname ?? "–"}</Cell>
                      <Cell point="dob" differs={r.differs}>{fmtDate(r.mother_dob)}</Cell>
                      <Cell point="babies" differs={r.differs}>
                        <div className="flex flex-wrap gap-1">
                          {r.babies.map((b, i) => (
                            <Badge key={i} variant="outline" className="tabular-nums">{b.gender === "Male" ? "M" : "F"} {b.weight}g</Badge>
                          ))}
                        </div>
                      </Cell>
                      <TableCell className="text-xs text-muted-foreground">
                        <div>{r.captured_by_name ?? "–"}</div>
                        <div>{fmtDateTime(r.created_at)}</div>
                      </TableCell>
                      <TableCell>
                        <Link href={`/app/deliveries/${r.id}`} className={buttonVariants({ variant: "outline", size: "sm" })}>
                          <ExternalLinkIcon /> Open
                        </Link>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          </div>
        ))}
      </DialogContent>
    </Dialog>
  )
}
