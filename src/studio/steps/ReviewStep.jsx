import {
  Card,
  Title,
  Text,
  Group,
  Button,
  Stack,
  SimpleGrid,
  Alert,
  Loader,
  List,
  Badge,
  Divider,
} from '@mantine/core';

function StatRow({ label, value }) {
  return (
    <Group justify="space-between" py={4}>
      <Text size="sm" c="dimmed">{label}</Text>
      <Text size="sm" fw={600}>{value}</Text>
    </Group>
  );
}

export function ReviewStep({ facility, schedule, loading, error, onBack, onRun }) {
  const totalTrucks = schedule.morningTrucks + schedule.dayTrucks + schedule.eveningTrucks;
  const totalOrders = schedule.morningOrders + schedule.dayOrders + schedule.eveningOrders;
  const floorSqft = Math.round(facility.grid_width * facility.grid_height * facility.cell_size_ft ** 2);
  const totalSlots = facility.rack_count * facility.slots_per_rack;
  const totalWorkers = facility.picker_count + facility.receiver_count + facility.packer_count + facility.shipper_count;

  return (
    <Stack gap="lg">
      <SimpleGrid cols={{ base: 1, md: 2 }} spacing="lg">

        <Card withBorder padding="lg" radius="md">
          <Title order={5} mb="md">Facility Summary</Title>
          <Stack gap={0}>
            <StatRow label="Floor area" value={`${floorSqft.toLocaleString()} sq ft`} />
            <Divider my={6} />
            <StatRow label="Storage racks" value={facility.rack_count} />
            <StatRow label="Total slots" value={totalSlots.toLocaleString()} />
            <Divider my={6} />
            <StatRow label="Receiving docks" value={facility.receiving_dock_count} />
            <StatRow label="Shipping docks" value={facility.shipping_dock_count} />
            <Divider my={6} />
            <StatRow label="Manual headcount" value={`${totalWorkers} workers`} />
            <StatRow label="Hourly labor cost" value={`$${facility.labor_cost_per_hour_usd}/hr`} />
          </Stack>
        </Card>

        <Card withBorder padding="lg" radius="md">
          <Title order={5} mb="md">Schedule Summary</Title>
          <Stack gap={0}>
            <StatRow label="Inbound trucks/day" value={totalTrucks} />
            <StatRow label="Packages per truck (avg)" value={schedule.manifestSizeAvg} />
            <StatRow label="Inbound units/day (est.)" value={(totalTrucks * schedule.manifestSizeAvg).toLocaleString()} />
            <Divider my={6} />
            <StatRow label="Outbound orders/day" value={totalOrders} />
            <StatRow label="Line items per order (avg)" value={schedule.linesPerOrder} />
            <Divider my={6} />
            <Group gap="xs" mt={4}>
              {['Morning', 'Day', 'Evening'].map((s, i) => (
                <Badge key={s} variant="light" size="sm">
                  {s}: {[schedule.morningOrders, schedule.dayOrders, schedule.eveningOrders][i]} orders
                </Badge>
              ))}
            </Group>
          </Stack>
        </Card>
      </SimpleGrid>

      <Card withBorder padding="lg" radius="md" bg="blue.0">
        <Title order={5} mb="sm">What happens when you click Run</Title>
        <List size="sm" spacing={6}>
          <List.Item>We simulate your manual warehouse — workers moving packages by hand</List.Item>
          <List.Item>We simulate the same warehouse with a robot fleet (AMRs)</List.Item>
          <List.Item>We calculate orders/hr, cost/order, and on-time rate for both</List.Item>
          <List.Item>You get a full ROI comparison with recommended robot count and payback period</List.Item>
        </List>
        <Text size="xs" c="dimmed" mt="sm">Typical runtime: 5–15 seconds</Text>
      </Card>

      {error ? (
        <Alert color="red" title="Analysis failed">
          {error}
        </Alert>
      ) : null}

      <Group justify="space-between">
        <Button variant="default" size="md" onClick={onBack} disabled={loading}>
          ← Back
        </Button>
        <Button
          size="md"
          onClick={onRun}
          loading={loading}
          leftSection={loading ? <Loader size="xs" color="white" /> : null}
        >
          {loading ? 'Running simulation…' : 'Run Analysis'}
        </Button>
      </Group>
    </Stack>
  );
}
