/** Visual infinite canvas workflow builder (Arcads-style) — React Flow. */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  ReactFlow,
  ReactFlowProvider,
  Background,
  BackgroundVariant,
  Controls,
  MiniMap,
  Handle,
  Position,
  addEdge,
  applyNodeChanges,
  applyEdgeChanges,
  type Connection,
  type Node,
  type Edge,
  type NodeProps,
  type OnNodesChange,
  type OnEdgesChange,
  type ReactFlowInstance,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { Layers, Save, Plus, Play } from "lucide-react";
import { Button, Card, PageHeader, SectionHeader, toast } from "@/components/ui";
import { cn } from "@/lib/cn";
import {
  workflows,
  type Workflow,
  type WorkflowCanvasGraph,
  type WorkflowTemplate,
} from "@/lib/api";
import { CreativeScorePanel } from "@/components/CreativeScorePanel";

type WfNodeKind = "brief" | "script" | "generate" | "post_production" | "score" | "export";

type WfNodeData = {
  label: string;
  kind: WfNodeKind;
  concept?: string;
  hook?: string;
};

const NODE_META: Record<WfNodeKind, { label: string; color: string }> = {
  brief: { label: "Brief", color: "violet" },
  script: { label: "Script", color: "blue" },
  generate: { label: "Generate", color: "emerald" },
  post_production: { label: "Post-prod pack", color: "amber" },
  score: { label: "Creative score", color: "pink" },
  export: { label: "Export", color: "zinc" },
};

function WorkflowNodeCard({ data }: NodeProps<Node<WfNodeData>>) {
  const meta = NODE_META[data.kind] || NODE_META.brief;
  return (
    <div
      className={cn(
        "min-w-[140px] rounded-xl px-3 py-2.5 ring-1 bg-white/90 shadow-lg",
        `ring-${meta.color}-500/30`,
      )}
      style={{ borderLeft: `3px solid var(--tw-ring-color, #8b5cf6)` }}
    >
      <Handle type="target" position={Position.Left} className="!bg-zinc-900" />
      <div className="text-[11px] font-semibold text-zinc-900">{data.label || meta.label}</div>
      {data.concept && (
        <div className="text-[9px] text-zinc-500 mt-1 line-clamp-2">{data.concept}</div>
      )}
      <Handle type="source" position={Position.Right} className="!bg-zinc-900" />
    </div>
  );
}

const nodeTypes = { workflow: WorkflowNodeCard };

const CANVAS_TEMPLATES: Array<{ id: string; name: string; nodes: WfNodeKind[] }> = [
  { id: "ugc_full", name: "UGC full pipeline", nodes: ["brief", "script", "generate", "post_production", "score", "export"] },
  { id: "hook_score", name: "Hook → Score → Export", nodes: ["brief", "score", "export"] },
  { id: "quick_gen", name: "Brief → Generate", nodes: ["brief", "generate", "export"] },
];

let nid = 1;
function nextId() {
  return `n-${nid++}`;
}

function buildTemplateNodes(kinds: WfNodeKind[]): Node<WfNodeData>[] {
  return kinds.map((kind, i) => ({
    id: nextId(),
    type: "workflow",
    position: { x: 80 + i * 200, y: 120 + (i % 2) * 60 },
    data: { label: NODE_META[kind].label, kind },
  }));
}

function graphFromFlow(nodes: Node<WfNodeData>[], edges: Edge[]): WorkflowCanvasGraph {
  return {
    nodes: nodes.map((n) => ({
      id: n.id,
      type: n.data.kind,
      position: n.position,
      data: { label: n.data.label, concept: n.data.concept, hook: n.data.hook },
    })),
    edges: edges.map((e) => ({ id: e.id, source: e.source, target: e.target })),
  };
}

function flowFromGraph(g: WorkflowCanvasGraph | null | undefined): {
  nodes: Node<WfNodeData>[];
  edges: Edge[];
} {
  if (!g?.nodes?.length) return { nodes: [], edges: [] };
  return {
    nodes: g.nodes.map((n) => ({
      id: n.id,
      type: "workflow",
      position: n.position,
      data: {
        label: String(n.data?.label || NODE_META[n.type as WfNodeKind]?.label || n.type),
        kind: (n.type as WfNodeKind) || "brief",
        concept: n.data?.concept as string | undefined,
        hook: n.data?.hook as string | undefined,
      },
    })),
    edges: (g.edges || []).map((e) => ({
      id: e.id,
      source: e.source,
      target: e.target,
    })),
  };
}

function CanvasInner() {
  const navigate = useNavigate();
  const wrapper = useRef<HTMLDivElement>(null);
  const [rf, setRf] = useState<ReactFlowInstance<Node<WfNodeData>, Edge> | null>(null);
  const [nodes, setNodes] = useState<Node<WfNodeData>[]>([]);
  const [edges, setEdges] = useState<Edge[]>([]);
  const [workflowsList, setWorkflowsList] = useState<Workflow[]>([]);
  const [templates, setTemplates] = useState<WorkflowTemplate[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [name, setName] = useState("Canvas workflow");
  const [saving, setSaving] = useState(false);
  const [scoreHook, setScoreHook] = useState("");

  const onNodesChange: OnNodesChange<Node<WfNodeData>> = useCallback(
    (ch) => setNodes((ns) => applyNodeChanges(ch, ns)),
    [],
  );
  const onEdgesChange: OnEdgesChange = useCallback(
    (ch) => setEdges((es) => applyEdgeChanges(ch, es)),
    [],
  );
  const onConnect = useCallback(
    (c: Connection) => setEdges((es) => addEdge({ ...c, id: `e-${es.length}` }, es)),
    [],
  );

  async function loadList() {
    const [wfs, tpls] = await Promise.all([
      workflows.list("ugc"),
      workflows.templates(),
    ]);
    setWorkflowsList(wfs);
    setTemplates(tpls);
  }

  useEffect(() => {
    loadList().catch(() => {});
  }, []);

  const briefNode = useMemo(
    () => nodes.find((n) => n.data.kind === "brief"),
    [nodes],
  );

  useEffect(() => {
    const c = briefNode?.data.concept || "";
    if (c) setScoreHook(c.slice(0, 200));
  }, [briefNode?.data.concept]);

  function addNode(kind: WfNodeKind) {
    const id = nextId();
    setNodes((ns) => [
      ...ns,
      {
        id,
        type: "workflow",
        position: { x: 100 + ns.length * 40, y: 80 + ns.length * 50 },
        data: { label: NODE_META[kind].label, kind },
      },
    ]);
  }

  function applyCanvasTemplate(tplId: string) {
    const tpl = CANVAS_TEMPLATES.find((t) => t.id === tplId);
    if (!tpl) return;
    nid = 100;
    const newNodes = buildTemplateNodes(tpl.nodes);
    const newEdges: Edge[] = [];
    for (let i = 0; i < newNodes.length - 1; i++) {
      newEdges.push({
        id: `e-${i}`,
        source: newNodes[i].id,
        target: newNodes[i + 1].id,
      });
    }
    setNodes(newNodes);
    setEdges(newEdges);
    setName(tpl.name);
    setSelectedId(null);
  }

  function loadWorkflow(wf: Workflow) {
    setSelectedId(wf.id);
    setName(wf.name);
    const { nodes: n, edges: e } = flowFromGraph(wf.canvas);
    if (n.length) {
      setNodes(n);
      setEdges(e);
    } else {
      applyCanvasTemplate("ugc_full");
    }
    const concept = String(wf.config?.concept || "");
    if (concept) {
      setNodes((prev) =>
        prev.map((node) =>
          node.data.kind === "brief"
            ? { ...node, data: { ...node.data, concept } }
            : node,
        ),
      );
    }
  }

  async function saveCanvas() {
    setSaving(true);
    try {
      const canvas = graphFromFlow(nodes, edges);
      const config = {
        concept: briefNode?.data.concept || "",
        target_seconds: 20,
        ai_model: "kling_v3",
        output_format: "tiktok",
        post_production_pack: nodes.some((n) => n.data.kind === "post_production"),
      };
      if (selectedId) {
        await workflows.update(selectedId, { name, config, canvas });
      } else {
        const created = await workflows.create({
          name,
          studio: "ugc",
          config,
          canvas,
          description: "Visual canvas workflow",
        });
        setSelectedId(created.id);
      }
      await loadList();
      toast({ title: "Canvas workflow saved", tone: "emerald" });
    } catch (e) {
      toast({ title: "Save failed", description: String(e), tone: "rose" });
    } finally {
      setSaving(false);
    }
  }

  async function runCanvas() {
    if (!selectedId) {
      await saveCanvas();
    }
    const id = selectedId;
    if (!id) return;
    try {
      const concept = briefNode?.data.concept || "";
      const r = await workflows.run(id, {
        concept: concept || undefined,
        auto_generate: nodes.some((n) => n.data.kind === "generate"),
      });
      toast({ title: `Run started — episode #${r.episode_id}`, tone: "emerald" });
      navigate(`/episodes/${r.episode_id}`);
    } catch (e) {
      toast({ title: "Run failed", description: String(e), tone: "rose" });
    }
  }

  return (
    <div className="flex h-full flex-col overflow-hidden">
      <div className="shrink-0 px-4 py-3 border-b border-zinc-200 flex items-center gap-3">
        <PageHeader
          title="Workflow Builder"
          description="Connect brief → script → generate → post-prod → score → export"
          icon={<Layers className="h-4 w-4" />}
        />
        <div className="flex-1" />
        <input
          className="input max-w-[200px] text-sm"
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <Button variant="secondary" size="sm" icon={<Save className="h-3.5 w-3.5" />} loading={saving} onClick={saveCanvas}>
          Save
        </Button>
        <Button variant="primary" size="sm" icon={<Play className="h-3.5 w-3.5" />} onClick={runCanvas}>
          Run
        </Button>
      </div>

      <div className="flex flex-1 min-h-0">
        <Card className="w-[240px] shrink-0 m-3 mr-0 p-3 space-y-3 overflow-y-auto rounded-r-none">
          <SectionHeader title="Add node" />
          {(Object.keys(NODE_META) as WfNodeKind[]).map((kind) => (
            <Button key={kind} variant="ghost" size="sm" className="w-full justify-start" onClick={() => addNode(kind)}>
              <Plus className="h-3 w-3 mr-1" />
              {NODE_META[kind].label}
            </Button>
          ))}
          <SectionHeader title="Templates" description="From UGC angle guides" />
          {CANVAS_TEMPLATES.map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => applyCanvasTemplate(t.id)}
              className="w-full text-left rounded-lg p-2 text-[11px] bg-zinc-50 ring-1 ring-zinc-200 hover:ring-zinc-300"
            >
              {t.name}
            </button>
          ))}
          {templates.slice(0, 4).map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => {
                setName(t.name);
                setSelectedId(null);
                applyCanvasTemplate("ugc_full");
              }}
              className="w-full text-left rounded-lg p-2 text-[10px] text-zinc-500 ring-1 ring-white/[0.04]"
            >
              {t.name}
            </button>
          ))}
          <SectionHeader title="Saved" />
          {workflowsList.map((wf) => (
            <button
              key={wf.id}
              type="button"
              onClick={() => loadWorkflow(wf)}
              className={cn(
                "w-full text-left rounded-lg p-2 text-[11px] ring-1",
                selectedId === wf.id
                  ? "bg-zinc-100 ring-zinc-300"
                  : "bg-zinc-50 ring-zinc-200",
              )}
            >
              {wf.name}
            </button>
          ))}
          {briefNode && (
            <div className="pt-2 border-t border-zinc-200">
              <label className="text-[10px] text-zinc-500 uppercase">Brief concept</label>
              <textarea
                className="input mt-1 text-[11px] resize-none"
                rows={3}
                value={briefNode.data.concept || ""}
                onChange={(e) => {
                  const v = e.target.value;
                  setNodes((ns) =>
                    ns.map((n) =>
                      n.id === briefNode.id
                        ? { ...n, data: { ...n.data, concept: v } }
                        : n,
                    ),
                  );
                }}
              />
            </div>
          )}
          <CreativeScorePanel hook={scoreHook} compact />
        </Card>

        <div className="flex-1 m-3 ml-0 rounded-xl ring-1 ring-zinc-200 overflow-hidden" ref={wrapper}>
          <ReactFlow<Node<WfNodeData>, Edge>
            nodes={nodes}
            edges={edges}
            onNodesChange={onNodesChange}
            onEdgesChange={onEdgesChange}
            onConnect={onConnect}
            onInit={setRf}
            nodeTypes={nodeTypes}
            fitView
            className="bg-white"
          >
            <Background variant={BackgroundVariant.Dots} gap={16} size={1} color="#333" />
            <Controls />
            <MiniMap nodeColor="#8b5cf6" maskColor="rgb(0,0,0,0.6)" />
          </ReactFlow>
        </div>
      </div>
    </div>
  );
}

export default function WorkflowCanvasPage() {
  return (
    <ReactFlowProvider>
      <CanvasInner />
    </ReactFlowProvider>
  );
}
