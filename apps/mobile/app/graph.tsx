import { ApiError, fractionToPercent, type GraphNode, type SkillNetworkResponse } from "@skillradar/shared";
import { useRouter } from "expo-router";
import { useEffect, useMemo, useState } from "react";
import { Pressable, SafeAreaView, ScrollView, Text, useWindowDimensions, View } from "react-native";
import Svg, { Circle, Defs, G, LinearGradient, Line, Rect, Stop, Text as SvgText } from "react-native-svg";
import { Button, ErrorText, Loading, styles } from "../src/components/ui";
import { api } from "../src/lib/api";
import { GRAPH_PANEL, labelledIds, listNodes, MOBILE_NODE_LIMIT, nodeDetailLines, panelNodeColour, prepareMobileGraph } from "../src/lib/graph";

function nodeRadius(node: GraphNode): number {
  return node.type === "user" ? 14 : node.type === "cluster" ? 12 : node.type === "job" ? 6 + 6 * (node.score ?? 0) : 8;
}

export default function SkillGraph() {
  const router = useRouter();
  const { width } = useWindowDimensions();
  const size = Math.max(240, Math.min(width - 32, 480));
  const [network, setNetwork] = useState<SkillNetworkResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<GraphNode | null>(null);

  useEffect(() => {
    api.getSkillNetwork({ limit: 120 }).then(setNetwork, (e) =>
      setError(e instanceof ApiError && e.status === 404 ? "Upload a resume to see your skill network." : "Could not load your skill network."),
    );
  }, []);

  const graph = useMemo(() => (network ? prepareMobileGraph(network, size) : null), [network, size]);
  if (error) return <ErrorText>{error}</ErrorText>;
  if (!graph) return <Loading />;
  const { jobs, skills } = listNodes(network ?? graph.network);
  const labels = labelledIds(graph.network.nodes, selected?.id ?? null);
  const byId = new Map((network ?? graph.network).nodes.map((n) => [n.id, n]));

  return (
    <SafeAreaView style={styles.screen}>
      <ScrollView contentContainerStyle={styles.content}>
        <Text style={styles.title}>Skill network</Text>
        <Text style={styles.muted}>{`Showing ${graph.network.nodes.length} of ${graph.total} nodes (at most ${MOBILE_NODE_LIMIT}). Emerald skills you have, amber are related, rose are missing. Jobs go from indigo to cyan as the match improves. Tap a node for details, the full lists are below.`}</Text>
        <Svg width={size} height={size} accessibilityLabel="Skill network graph">
          <Defs>
            <LinearGradient id="panel" x1="0" y1="0" x2="1" y2="1">
              <Stop offset="0" stopColor={GRAPH_PANEL.from} />
              <Stop offset="1" stopColor={GRAPH_PANEL.to} />
            </LinearGradient>
          </Defs>
          <Rect x={0} y={0} width={size} height={size} rx={16} fill="url(#panel)" />
          {graph.network.edges.map((edge) => {
            const a = graph.layout[edge.source];
            const b = graph.layout[edge.target];
            if (!a || !b) return null;
            const active = selected !== null && (edge.source === selected.id || edge.target === selected.id);
            return <Line key={`${edge.source}-${edge.target}`} x1={a.x} y1={a.y} x2={b.x} y2={b.y} stroke={active ? GRAPH_PANEL.edgeActive : GRAPH_PANEL.edge} strokeOpacity={active ? 0.85 : 0.18} strokeWidth={active ? 2 : 1} />;
          })}
          {graph.network.nodes.map((node) => {
            const at = graph.layout[node.id];
            if (!at) return null;
            return <Circle key={node.id} cx={at.x} cy={at.y} r={nodeRadius(node)} fill={panelNodeColour(node)} stroke={selected?.id === node.id ? GRAPH_PANEL.selected : GRAPH_PANEL.outline} strokeWidth={selected?.id === node.id ? 3 : 1} onPress={() => setSelected(node)} />;
          })}
          {graph.network.nodes.filter((n) => labels.has(n.id)).map((node) => {
            const at = graph.layout[node.id];
            if (!at) return null;
            const text = node.type === "job" ? (node.title ?? node.label) : node.label;
            const shown = text.length > 22 ? `${text.slice(0, 21)}…` : text;
            const y = at.y + nodeRadius(node) + 12;
            return (
              <G key={`label-${node.id}`}>
                <SvgText x={at.x} y={y} fontSize={11} fontWeight="600" textAnchor="middle" fill={GRAPH_PANEL.outline} stroke={GRAPH_PANEL.outline} strokeOpacity={GRAPH_PANEL.outlineOpacity} strokeWidth={3}>{shown}</SvgText>
                <SvgText x={at.x} y={y} fontSize={11} fontWeight="600" textAnchor="middle" fill={GRAPH_PANEL.label}>{shown}</SvgText>
              </G>
            );
          })}
        </Svg>
        {selected ? (
          <View style={styles.card}>
            <Text style={styles.heading}>{selected.label}</Text>
            {nodeDetailLines(selected).map((line) => (
              <Text key={line} style={styles.body}>{line}</Text>
            ))}
            {selected.type === "job" && selected.job_id ? <Button title="Open job" onPress={() => router.push(`/jobs/${selected.job_id}`)} /> : null}
            {(selected.resources ?? []).slice(0, 3).map((r) => (
              <Text key={r.id} style={styles.muted}>{`${r.title} (${r.provider}${r.is_free ? ", free" : ""})`}</Text>
            ))}
          </View>
        ) : null}
        <Text style={styles.heading}>Jobs</Text>
        {jobs.map((node) => (
          <Pressable key={node.id} onPress={() => setSelected(byId.get(node.id) ?? node)} style={styles.card}>
            <Text style={styles.body}>{node.title ?? node.label}</Text>
            <Text style={styles.muted}>{`${node.company ?? "Unknown company"} · ${fractionToPercent(node.score)}%`}</Text>
          </Pressable>
        ))}
        <Text style={styles.heading}>Skills</Text>
        {skills.map((node) => (
          <Pressable key={node.id} onPress={() => setSelected(node)} style={styles.card}>
            <Text style={styles.body}>{node.label}</Text>
            <Text style={styles.muted}>{node.status ?? "missing"}</Text>
          </Pressable>
        ))}
      </ScrollView>
    </SafeAreaView>
  );
}
