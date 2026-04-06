import { Card, Title, Text, Group, Stack, SimpleGrid, Badge, Divider, Progress } from '@mantine/core';

function MetricRow({ label, manual, automated, higherIsBetter = true }) {
  const manualVal = parseFloat(manual) || 0;
  const autoVal = parseFloat(automated) || 0;
  const autoIsWinner = higherIsBetter ? autoVal >= manualVal : autoVal <= manualVal;
  const delta = autoVal - manualVal;
  const deltaStr = delta >= 0 ? `+${delta.toFixed(2)}` : delta.toFixed(2);

  return (
    <Group justify="space-between" wrap="nowrap" py={6}>
      <Text size="sm" c="dimmed" miw={160}>{label}</Text>
      <Group gap="xl" wrap="nowrap">
        <Text size="sm" w={80} ta="right">{manual}</Text>
        <Badge
          size="sm"
          variant="light"
          color={autoIsWinner ? 'green' : 'red'}
          w={70}
          ta="center"
        >
          {deltaStr}
        </Badge>
        <Text size="sm" fw={600} w={80} ta="right" c={autoIsWinner ? 'green.7' : 'red.6'}>
          {automated}
        </Text>
      </Group>
    </Group>
  );
}

function ColumnHeader({ label, sub, color }) {
  return (
    <Stack gap={2} align="center">
      <Badge size="lg" color={color} variant="filled">{label}</Badge>
      <Text size="xs" c="dimmed">{sub}</Text>
    </Stack>
  );
}

export function BeforeAfterPanel({ results }) {
  const { manualReport, automatedReport, comparisonDeltas, roiProjection: roi } = results;

  const manualCompleted = manualReport.summary.outboundCompleted;
  const autoCompleted = automatedReport.summary.outboundCompleted;
  const maxCompleted = Math.max(manualCompleted, autoCompleted, 1);

  return (
    <Stack gap="lg">

      {/* Visual throughput bars */}
      <Card withBorder radius="md" padding="lg">
        <Title order={5} mb="lg">Throughput Comparison</Title>
        <Stack gap="md">
          <div>
            <Group justify="space-between" mb={4}>
              <Text size="sm">Manual (current)</Text>
              <Text size="sm" fw={600}>{manualCompleted} orders completed</Text>
            </Group>
            <Progress value={(manualCompleted / maxCompleted) * 100} color="gray" size="lg" radius="sm" />
          </div>
          <div>
            <Group justify="space-between" mb={4}>
              <Text size="sm">Automated (AMR fleet)</Text>
              <Text size="sm" fw={600} c="green.7">{autoCompleted} orders completed</Text>
            </Group>
            <Progress value={(autoCompleted / maxCompleted) * 100} color="green" size="lg" radius="sm" />
          </div>
        </Stack>
        <Text size="xs" c="dimmed" mt="sm">
          Over the same simulated time window. Same facility, same order volume.
        </Text>
      </Card>

      {/* Metric table */}
      <Card withBorder radius="md" padding="lg">
        <Group justify="space-between" mb="md" align="flex-end">
          <Title order={5}>Metric Comparison</Title>
          <Group gap="xl">
            <ColumnHeader label="MANUAL" sub="current state" color="gray" />
            <ColumnHeader label="AUTOMATED" sub="with AMRs" color="green" />
          </Group>
        </Group>

        <Stack gap={0}>
          {[
            { label: 'Orders / hour', manual: roi.ordersPerHourManual.toFixed(1), automated: roi.ordersPerHourAutomated.toFixed(1), higherIsBetter: true },
            { label: 'On-time completion %', manual: `${roi.onTimeRateManual.toFixed(1)}%`, automated: `${roi.onTimeRateAutomated.toFixed(1)}%`, higherIsBetter: true },
            { label: 'Cost per order', manual: `$${roi.costPerOrderManual.toFixed(2)}`, automated: `$${roi.costPerOrderAutomated.toFixed(2)}`, higherIsBetter: false },
            { label: 'Worker bottleneck ticks', manual: manualReport.summary.workerBottleneckTicks, automated: automatedReport.summary.workerBottleneckTicks, higherIsBetter: false },
          ].map((row, i) => (
            <div key={row.label}>
              {i > 0 ? <Divider my={2} /> : null}
              <MetricRow {...row} />
            </div>
          ))}
        </Stack>
      </Card>

      {/* Simulation metadata */}
      <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="md">
        <Card withBorder radius="md" padding="md" bg="gray.0">
          <Text size="xs" fw={700} mb="xs" c="dimmed">MANUAL SIMULATION</Text>
          <Text size="xs">Mode: manual worker transport model</Text>
          <Text size="xs">Workers in transport: {manualReport.summary.workerCount}</Text>
          <Text size="xs">Robots: 0</Text>
          <Text size="xs">Outbound completed: {manualCompleted}</Text>
        </Card>
        <Card withBorder radius="md" padding="md" bg="green.0">
          <Text size="xs" fw={700} mb="xs" c="dimmed">AUTOMATED SIMULATION</Text>
          <Text size="xs">Mode: AMR fleet (CBS planner)</Text>
          <Text size="xs">Robot fleet: {automatedReport.summary.robotCount} AMRs</Text>
          <Text size="xs">Workers: {automatedReport.summary.workerCount}</Text>
          <Text size="xs">Outbound completed: {autoCompleted}</Text>
        </Card>
      </SimpleGrid>
    </Stack>
  );
}
