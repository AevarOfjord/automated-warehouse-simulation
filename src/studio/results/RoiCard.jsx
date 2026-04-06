import { Card, Title, Text, Group, Stack, SimpleGrid, ThemeIcon, Divider } from '@mantine/core';

function Metric({ label, value, sub, highlight }) {
  return (
    <Stack gap={2} align="center">
      <Text size="xl" fw={800} c={highlight ? 'green.7' : 'dark'} ta="center">
        {value}
      </Text>
      <Text size="xs" fw={600} ta="center">{label}</Text>
      {sub ? <Text size="xs" c="dimmed" ta="center">{sub}</Text> : null}
    </Stack>
  );
}

export function RoiCard({ roi }) {
  const gainPct = roi.throughputGainPercent;
  const isPositive = gainPct > 0;

  return (
    <Stack gap="lg">
      {/* Hero numbers */}
      <SimpleGrid cols={{ base: 2, sm: 4 }} spacing="md">
        <Card withBorder radius="md" padding="lg">
          <Metric
            label="Throughput gain"
            value={`${isPositive ? '+' : ''}${gainPct.toFixed(1)}%`}
            sub="orders per hour"
            highlight={isPositive}
          />
        </Card>
        <Card withBorder radius="md" padding="lg">
          <Metric
            label="Annual labor savings"
            value={`$${(roi.annualLaborSavingsUsd / 1000).toFixed(0)}k`}
            sub="from displaced headcount"
            highlight
          />
        </Card>
        <Card withBorder radius="md" padding="lg">
          <Metric
            label="Cost per order"
            value={`$${roi.costPerOrderAutomated.toFixed(2)}`}
            sub={`vs $${roi.costPerOrderManual.toFixed(2)} manual`}
            highlight
          />
        </Card>
        <Card withBorder radius="md" padding="lg">
          <Metric
            label="Payback period"
            value={`${roi.paybackMonths.toFixed(1)} mo`}
            sub="at current labor cost"
          />
        </Card>
      </SimpleGrid>

      {/* Detailed table */}
      <Card withBorder radius="md" padding="lg">
        <Title order={5} mb="md">Full ROI Breakdown</Title>
        <Stack gap={0}>
          {[
            ['Orders / hour (manual)', `${roi.ordersPerHourManual.toFixed(1)}`],
            ['Orders / hour (automated)', `${roi.ordersPerHourAutomated.toFixed(1)}`],
            ['Throughput gain', `+${gainPct.toFixed(1)}%`],
            ['On-time rate (manual)', `${roi.onTimeRateManual.toFixed(1)}%`],
            ['On-time rate (automated)', `${roi.onTimeRateAutomated.toFixed(1)}%`],
          ].map(([label, value], i) => (
            <div key={label}>
              {i > 0 ? <Divider my={6} /> : null}
              <Group justify="space-between">
                <Text size="sm" c="dimmed">{label}</Text>
                <Text size="sm" fw={600}>{value}</Text>
              </Group>
            </div>
          ))}
        </Stack>
        <Divider my="md" />
        <Stack gap={0}>
          {[
            ['Annual extra orders', `${Math.round(roi.annualThroughputGainOrders).toLocaleString()}`],
            ['Annual labor savings', `$${roi.annualLaborSavingsUsd.toLocaleString('en-US', { maximumFractionDigits: 0 })}`],
            ['Cost/order (manual)', `$${roi.costPerOrderManual.toFixed(2)}`],
            ['Cost/order (automated)', `$${roi.costPerOrderAutomated.toFixed(2)}`],
            ['Fleet payback', `${roi.paybackMonths.toFixed(1)} months`],
          ].map(([label, value], i) => (
            <div key={label}>
              {i > 0 ? <Divider my={6} /> : null}
              <Group justify="space-between">
                <Text size="sm" c="dimmed">{label}</Text>
                <Text size="sm" fw={600}>{value}</Text>
              </Group>
            </div>
          ))}
        </Stack>
      </Card>
    </Stack>
  );
}
