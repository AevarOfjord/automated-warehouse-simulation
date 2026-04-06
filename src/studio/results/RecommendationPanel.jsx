import { Card, Title, Text, Group, Stack, SimpleGrid, Badge, List, Divider } from '@mantine/core';

function StatBlock({ label, value, sub }) {
  return (
    <Card withBorder radius="md" padding="md">
      <Text size="xl" fw={800} c="blue.7">{value}</Text>
      <Text size="sm" fw={600}>{label}</Text>
      {sub ? <Text size="xs" c="dimmed">{sub}</Text> : null}
    </Card>
  );
}

export function RecommendationPanel({ recommendation }) {
  const rec = recommendation;
  const capex = rec.estimatedFleetCapexUsd;

  return (
    <Stack gap="lg">

      {/* Key numbers */}
      <SimpleGrid cols={{ base: 2, sm: 4 }} spacing="md">
        <StatBlock
          label="Recommended AMRs"
          value={rec.recommendedRobotCount}
          sub={rec.robotType}
        />
        <StatBlock
          label="Charging stations"
          value={rec.chargerCount}
          sub="1 per 3 robots"
        />
        <StatBlock
          label="Fleet CAPEX"
          value={`$${(capex / 1000).toFixed(0)}k`}
          sub="AMRs + chargers"
        />
        <StatBlock
          label="Target utilization"
          value={`${rec.targetUtilizationPercent}%`}
          sub="with 20% headroom"
        />
      </SimpleGrid>

      {/* Robot spec */}
      <Card withBorder radius="md" padding="lg">
        <Title order={5} mb="md">Recommended Robot Spec</Title>
        <Group gap="md" mb="md" wrap="wrap">
          <Badge variant="light" size="md">{rec.robotType}</Badge>
          <Badge variant="light" size="md" color="gray">150 ft/min travel speed</Badge>
          <Badge variant="light" size="md" color="gray">50 kg payload</Badge>
          <Badge variant="light" size="md" color="gray">~$35k/unit CAPEX</Badge>
        </Group>
        <Text size="sm" c="dimmed">
          Standard goods-to-person AMR class. Compatible with any major vendor (Locus, 6 River,
          Geek+, Fetch). The orchestration layer is vendor-agnostic.
        </Text>
      </Card>

      {/* Conveyor recommendations */}
      <Card withBorder radius="md" padding="lg">
        <Title order={5} mb="md">Conveyor Recommendations</Title>
        <List size="sm" spacing={6}>
          {rec.conveyorRecommendations.map((item, i) => (
            <List.Item key={i}>{item}</List.Item>
          ))}
        </List>
      </Card>

      {/* Sizing reasoning */}
      <Card withBorder radius="md" padding="lg">
        <Title order={5} mb="md">How We Sized the Fleet</Title>
        <Stack gap={0}>
          {rec.reasoning.map((line, i) => (
            <div key={i}>
              {i > 0 ? <Divider my={8} /> : null}
              <Text size="sm" c="dimmed">{line}</Text>
            </div>
          ))}
        </Stack>
      </Card>
    </Stack>
  );
}
