import { ApiError, type GraphNode, type SkillNetworkResponse } from "@skillradar/shared";
import { useRouter } from "expo-router";
import { useEffect, useMemo, useState } from "react";
import { Pressable, SafeAreaView, ScrollView, Text, useWindowDimensions, View } from "react-native";
import Svg, { Circle, Line } from "react-native-svg";
import { Button, ErrorText, Loading, styles } from "../src/components/ui";
import { api } from "../src/lib/api";
import { edgeColour, edgeWidth, listNodes, MOBILE_JOB_LIMIT, nodeColour, nodeDetailLines, prepareMobileGraph } from "../src/lib/graph";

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
  const { jobs, skills } = listNodes(graph.network);
  const byId = new Map(graph.network.nodes.map((n) => [n.id, n]));

  return (
    <SafeAreaView style={styles.screen}>
      <ScrollView contentContainerStyle={styles.content}>
        <Text style={styles.title}>Skill network</Text>
        <Text style={styles.muted}>{`Your best ${MOBILE_JOB_LIMIT} matches. Green skills you have, amber are related, red are missing.`}</Text>
        <Svg width={size} height={size} accessibilityLabel="Skill network graph">
          {graph.network.edges.map((edge) => {
            const a = graph.layout[edge.source];
            const b = graph.layout[edge.target];
            if (!a || !b) return null;
            return <Line key={`${edge.source}-${edge.target}`} x1={a.x} y1={a.y} x2={b.x} y2={b.y} stroke={edgeColour(edge.weight)} strokeWidth={Math.min(edgeWidth(edge.weight), 3)} />;
          })}
          {graph.network.nodes.map((node) => {
            const at = graph.layout[node.id];
            if (!at) return null;
            return <Circle key={node.id} cx={at.x} cy={at.y} r={nodeRadius(node)} fill={nodeColour(node)} stroke={selected?.id === node.id ? "#0f172a" : "#fff"} strokeWidth={2} onPress={() => setSelected(node)} />;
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
            <Text style={styles.muted}>{`${node.company ?? "Unknown company"} · ${Math.round((node.score ?? 0) * 100)}%`}</Text>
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
