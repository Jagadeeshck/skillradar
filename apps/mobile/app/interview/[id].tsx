import { ApiError, type InterviewAttemptRead, type InterviewPrepRead } from "@skillradar/shared";
import { useLocalSearchParams } from "expo-router";
import { useEffect, useState } from "react";
import { SafeAreaView, ScrollView, Text, View } from "react-native";
import { Button, Chip, ErrorText, Field, Loading, styles } from "../../src/components/ui";
import { api } from "../../src/lib/api";
import { canSubmitAnswer, checklistProgress, practiceScoreLabel, toggleItem } from "../../src/lib/interview";

export default function InterviewPrep() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const prepId = Number(id);
  const [prep, setPrep] = useState<InterviewPrepRead | null>(null);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [attempts, setAttempts] = useState<Record<string, InterviewAttemptRead>>({});
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.getInterviewPrep(prepId).then(setPrep, (e) => setError(e instanceof ApiError && e.status === 404 ? "Preparation not found." : "Could not load interview preparation."));
  }, [prepId]);

  async function toggle(key: string) {
    if (!prep) return;
    const items = toggleItem(prep.content.checklist, key);
    const before = prep;
    setPrep({ ...prep, content: { ...prep.content, checklist: items } });
    try {
      setPrep(await api.updateInterviewChecklist(prepId, items.map(({ key: k, done }) => ({ key: k, done: !!done }))));
    } catch {
      setPrep(before);
      setError("Could not save the checklist.");
    }
  }

  async function practise(questionKey: string) {
    setError(null);
    setBusy(true);
    try {
      const attempt = await api.practiceInterviewAnswer(prepId, { question_key: questionKey, answer: answers[questionKey] ?? "" });
      setAttempts((current) => ({ ...current, [questionKey]: attempt }));
    } catch {
      setError("Could not score your answer.");
    }
    setBusy(false);
  }

  if (error && !prep) return <ErrorText>{error}</ErrorText>;
  if (!prep) return <Loading />;
  const progress = checklistProgress(prep.content.checklist);
  const questions = [
    ...prep.content.technical.map((q) => ({ key: q.key, text: q.question, label: q.skill ?? "Technical" })),
    ...prep.content.behavioural.map((q) => ({ key: q.key, text: q.prompt, label: q.competency })),
  ];
  return (
    <SafeAreaView style={styles.screen}>
      <ScrollView contentContainerStyle={styles.content}>
        <Text style={styles.title}>{prep.title}</Text>
        {error ? <ErrorText>{error}</ErrorText> : null}
        <Text style={styles.heading}>Topics to revise</Text>
        <View style={styles.row}>
          {prep.content.topics.map((topic) => (
            <Chip key={topic.skill}>{`${topic.skill}${topic.user_has ? "" : " (gap)"}`}</Chip>
          ))}
        </View>
        <Text style={styles.heading}>{`Checklist ${progress.done}/${progress.total} (${progress.percent}%)`}</Text>
        {prep.content.checklist.map((item) => (
          <Button key={item.key} title={`${item.done ? "☑" : "☐"} ${item.label}`} variant="secondary" onPress={() => toggle(item.key)} />
        ))}
        <Text style={styles.heading}>Practice</Text>
        <Text style={styles.muted}>Scores are a keyword and structure check, not a judgement of whether your answer is right.</Text>
        {questions.map((q) => {
          const attempt = attempts[q.key];
          return (
            <View key={q.key} style={styles.card}>
              <Chip>{q.label}</Chip>
              <Text style={styles.body}>{q.text}</Text>
              <Field label="Your answer" value={answers[q.key] ?? ""} multiline autoCapitalize="sentences" style={[styles.input, { minHeight: 100 }]} onChangeText={(text) => setAnswers((c) => ({ ...c, [q.key]: text }))} />
              <Button title="Score my answer" onPress={() => practise(q.key)} disabled={!canSubmitAnswer(answers[q.key] ?? "", busy)} />
              {attempt ? (
                <View>
                  <Text style={styles.heading}>{practiceScoreLabel(attempt.score)}</Text>
                  {attempt.feedback.covered.length ? <Text style={styles.body}>{`Covered: ${attempt.feedback.covered.join(", ")}`}</Text> : null}
                  {attempt.feedback.missed.length ? <Text style={styles.body}>{`Missed: ${attempt.feedback.missed.join(", ")}`}</Text> : null}
                  {attempt.feedback.tips.map((tip) => (
                    <Text key={tip} style={styles.muted}>{`• ${tip}`}</Text>
                  ))}
                </View>
              ) : null}
            </View>
          );
        })}
      </ScrollView>
    </SafeAreaView>
  );
}
