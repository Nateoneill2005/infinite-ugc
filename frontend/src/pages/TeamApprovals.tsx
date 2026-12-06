/** Team & Approvals — manage team members + creative approval workflow. */
import { useState, useEffect, useCallback } from "react";
import {
  Plus, Trash2, Check, X, Clock, UserPlus, Shield,
} from "lucide-react";
import { BlurFade } from "@/components/ui/blur-fade";
import {
  team, approvals, creatives,
  type TeamMember, type ApprovalRequest, type AdCreative,
} from "@/lib/api";
import { Button, Card, SectionHeader, toast } from "@/components/ui";

const ROLES = ["viewer", "editor", "reviewer", "admin"] as const;
const ROLE_COLORS: Record<string, string> = {
  viewer: "bg-zinc-500/20 text-zinc-400",
  editor: "bg-blue-500/20 text-blue-300",
  reviewer: "bg-purple-500/20 text-purple-300",
  admin: "bg-emerald-500/20 text-emerald-300",
};
const APPROVAL_COLORS: Record<string, string> = {
  pending: "bg-amber-500/20 text-amber-300",
  approved: "bg-emerald-500/20 text-emerald-300",
  rejected: "bg-red-500/20 text-red-300",
  revision: "bg-blue-500/20 text-blue-300",
};

export default function TeamApprovalsPage() {
  const [members, setMembers] = useState<TeamMember[]>([]);
  const [approvalList, setApprovalList] = useState<ApprovalRequest[]>([]);
  const [creativeList, setCreativeList] = useState<AdCreative[]>([]);
  const [tab, setTab] = useState<"team" | "approvals">("team");
  const [addingMember, setAddingMember] = useState(false);
  const [addingApproval, setAddingApproval] = useState(false);
  const [memberForm, setMemberForm] = useState({ name: "", email: "", role: "editor" });
  const [approvalForm, setApprovalForm] = useState({
    creative_id: 0, reviewer_id: 0, note: "",
  });

  const load = useCallback(async () => {
    try {
      const [m, a, c] = await Promise.all([
        team.list(), approvals.list(), creatives.list(),
      ]);
      setMembers(m);
      setApprovalList(a);
      setCreativeList(c);
    } catch {
      // Silent fail — page will show empty state
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  async function handleAddMember() {
    if (!memberForm.name.trim() || !memberForm.email.trim()) return;
    await team.create(memberForm);
    setMemberForm({ name: "", email: "", role: "editor" });
    setAddingMember(false);
    toast({ title: "Team member added", tone: "emerald" });
    load();
  }

  async function handleDeleteMember(id: number) {
    await team.delete(id);
    toast({ title: "Removed", tone: "amber" });
    load();
  }

  async function handleRoleChange(id: number, role: string) {
    await team.update(id, { role } as Partial<TeamMember>);
    toast({ title: `Role → ${role}`, tone: "emerald" });
    load();
  }

  async function handleCreateApproval() {
    if (!approvalForm.creative_id) return;
    await approvals.create({
      creative_id: approvalForm.creative_id,
      reviewer_id: approvalForm.reviewer_id || undefined,
      note: approvalForm.note,
    });
    setApprovalForm({ creative_id: 0, reviewer_id: 0, note: "" });
    setAddingApproval(false);
    toast({ title: "Approval request sent", tone: "emerald" });
    load();
  }

  async function handleDecision(id: number, status: string) {
    const note = status === "rejected" ? "Needs revision" : "";
    await approvals.decide(id, status, note);
    toast({
      title: status === "approved" ? "Approved" : "Rejected",
      tone: status === "approved" ? "emerald" : "amber",
    });
    load();
  }

  const reviewers = members.filter(
    (m) => m.role === "reviewer" || m.role === "admin",
  );

  return (
    <div className="px-6 py-6 max-w-[1100px] mx-auto space-y-6">
      <BlurFade delay={0.05} inView>
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-zinc-900">
            Team & Approvals
          </h1>
          <p className="text-[13px] text-zinc-500 mt-1">
            {members.length} members · {approvalList.filter((a) => a.status === "pending").length} pending approvals
          </p>
        </div>
        <div className="flex gap-2">
          <button
            onClick={() => setTab("team")}
            className={`px-3 py-1.5 rounded-lg text-[12px] font-medium transition ${
              tab === "team"
                ? "bg-zinc-100 text-zinc-700"
                : "text-zinc-500 hover:text-zinc-700"
            }`}
          >
            Team
          </button>
          <button
            onClick={() => setTab("approvals")}
            className={`px-3 py-1.5 rounded-lg text-[12px] font-medium transition ${
              tab === "approvals"
                ? "bg-zinc-100 text-zinc-700"
                : "text-zinc-500 hover:text-zinc-700"
            }`}
          >
            Approvals
          </button>
        </div>
      </div>
      </BlurFade>

      {tab === "team" && (
        <>
          <div className="flex justify-end">
            <Button onClick={() => setAddingMember(true)}>
              <UserPlus className="h-3.5 w-3.5 mr-1" /> Add Member
            </Button>
          </div>

          {addingMember && (
            <Card className="p-4 space-y-3">
              <div className="grid grid-cols-3 gap-3">
                <input
                  className="px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
                  placeholder="Name"
                  value={memberForm.name}
                  onChange={(e) => setMemberForm({ ...memberForm, name: e.target.value })}
                />
                <input
                  className="px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
                  placeholder="Email"
                  value={memberForm.email}
                  onChange={(e) => setMemberForm({ ...memberForm, email: e.target.value })}
                />
                <select
                  className="px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
                  value={memberForm.role}
                  onChange={(e) => setMemberForm({ ...memberForm, role: e.target.value })}
                >
                  {ROLES.map((r) => (
                    <option key={r} value={r}>{r}</option>
                  ))}
                </select>
              </div>
              <div className="flex gap-2">
                <Button onClick={handleAddMember}>Add</Button>
                <Button variant="ghost" onClick={() => setAddingMember(false)}>Cancel</Button>
              </div>
            </Card>
          )}

          <div className="space-y-2">
            {members.map((m) => (
              <Card key={m.id} className="p-4 flex items-center gap-4">
                <div className="w-9 h-9 rounded-full bg-gradient-to-br from-violet-500 to-purple-600 flex items-center justify-center text-white font-bold text-[14px]">
                  {m.name.charAt(0).toUpperCase()}
                </div>
                <div className="flex-1">
                  <div className="text-[13px] font-semibold text-zinc-900">{m.name}</div>
                  <div className="text-[11px] text-zinc-500">{m.email}</div>
                </div>
                <select
                  className="px-2 py-1 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-800 text-[11px]"
                  value={m.role}
                  onChange={(e) => handleRoleChange(m.id, e.target.value)}
                >
                  {ROLES.map((r) => (
                    <option key={r} value={r}>{r}</option>
                  ))}
                </select>
                <span className={`text-[9px] px-1.5 py-0.5 rounded-full font-semibold uppercase ${ROLE_COLORS[m.role] || ROLE_COLORS.viewer}`}>
                  {m.role}
                </span>
                <button
                  onClick={() => handleDeleteMember(m.id)}
                  className="p-1 text-zinc-600 hover:text-red-400 transition"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </Card>
            ))}
          </div>
        </>
      )}

      {tab === "approvals" && (
        <>
          <div className="flex justify-end">
            <Button onClick={() => setAddingApproval(true)}>
              <Shield className="h-3.5 w-3.5 mr-1" /> Request Approval
            </Button>
          </div>

          {addingApproval && (
            <Card className="p-4 space-y-3">
              <div className="grid grid-cols-2 gap-3">
                <select
                  className="px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
                  value={approvalForm.creative_id}
                  onChange={(e) =>
                    setApprovalForm({ ...approvalForm, creative_id: Number(e.target.value) })
                  }
                >
                  <option value={0}>Select creative...</option>
                  {creativeList.map((c) => (
                    <option key={c.id} value={c.id}>{c.name}</option>
                  ))}
                </select>
                <select
                  className="px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px]"
                  value={approvalForm.reviewer_id}
                  onChange={(e) =>
                    setApprovalForm({ ...approvalForm, reviewer_id: Number(e.target.value) })
                  }
                >
                  <option value={0}>Any reviewer</option>
                  {reviewers.map((r) => (
                    <option key={r.id} value={r.id}>{r.name}</option>
                  ))}
                </select>
              </div>
              <textarea
                className="w-full px-3 py-2 rounded-lg bg-zinc-100 border border-zinc-200 text-zinc-900 text-[13px] h-16"
                placeholder="Note for reviewer..."
                value={approvalForm.note}
                onChange={(e) => setApprovalForm({ ...approvalForm, note: e.target.value })}
              />
              <div className="flex gap-2">
                <Button onClick={handleCreateApproval}>Submit</Button>
                <Button variant="ghost" onClick={() => setAddingApproval(false)}>Cancel</Button>
              </div>
            </Card>
          )}

          <div className="space-y-2">
            {approvalList.map((a) => {
              const creative = creativeList.find((c) => c.id === a.creative_id);
              const reviewer = members.find((m) => m.id === a.reviewer_id);
              return (
                <Card key={a.id} className="p-4 flex items-center gap-4">
                  <span className={`text-[9px] px-2 py-0.5 rounded-full font-bold uppercase ${APPROVAL_COLORS[a.status] || APPROVAL_COLORS.pending}`}>
                    {a.status}
                  </span>
                  <div className="flex-1">
                    <div className="text-[13px] font-medium text-zinc-800">
                      {creative?.name || `Creative #${a.creative_id}`}
                    </div>
                    <div className="text-[10px] text-zinc-500">
                      {reviewer ? `Reviewer: ${reviewer.name}` : "Any reviewer"} ·{" "}
                      {new Date(a.created_at * 1000).toLocaleDateString()}
                    </div>
                    {a.note && (
                      <p className="text-[10px] text-zinc-500 mt-1 italic">{a.note}</p>
                    )}
                    {a.decision_note && (
                      <p className="text-[10px] text-zinc-400 mt-1">
                        Decision: {a.decision_note}
                      </p>
                    )}
                  </div>
                  {a.status === "pending" && (
                    <div className="flex gap-1">
                      <button
                        onClick={() => handleDecision(a.id, "approved")}
                        className="p-1.5 rounded-lg bg-emerald-500/20 text-emerald-300 hover:bg-emerald-500/30 transition"
                        title="Approve"
                      >
                        <Check className="h-4 w-4" />
                      </button>
                      <button
                        onClick={() => handleDecision(a.id, "rejected")}
                        className="p-1.5 rounded-lg bg-red-500/20 text-red-300 hover:bg-red-500/30 transition"
                        title="Reject"
                      >
                        <X className="h-4 w-4" />
                      </button>
                    </div>
                  )}
                </Card>
              );
            })}
          </div>
        </>
      )}
    </div>
  );
}