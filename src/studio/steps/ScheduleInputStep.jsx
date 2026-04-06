import {
  Card,
  Title,
  Text,
  Slider,
  Group,
  Button,
  Stack,
  Divider,
  SimpleGrid,
  Table,
  NumberInput,
} from '@mantine/core';

function SliderField({ label, description, value, onChange, min, max, step = 1 }) {
  return (
    <Stack gap={4}>
      <Group justify="space-between">
        <div>
          <Text size="sm" fw={500}>{label}</Text>
          {description ? <Text size="xs" c="dimmed">{description}</Text> : null}
        </div>
        <Text size="sm" fw={700} c="blue">{value}</Text>
      </Group>
      <Slider
        value={value}
        onChange={onChange}
        min={min}
        max={max}
        step={step}
        label={null}
      />
    </Stack>
  );
}

const SHIFTS = [
  { key: 'morning', label: 'Morning', truckKey: 'morningTrucks', orderKey: 'morningOrders', waveKey: 'morningWaves' },
  { key: 'day',     label: 'Day',     truckKey: 'dayTrucks',     orderKey: 'dayOrders',     waveKey: 'dayWaves'     },
  { key: 'evening', label: 'Evening', truckKey: 'eveningTrucks', orderKey: 'eveningOrders', waveKey: 'eveningWaves' },
];

export function ScheduleInputStep({ schedule, onChange, onBack, onNext }) {
  function update(key, value) {
    onChange({ ...schedule, [key]: value });
  }

  const totalTrucks = schedule.morningTrucks + schedule.dayTrucks + schedule.eveningTrucks;
  const totalOrders = schedule.morningOrders + schedule.dayOrders + schedule.eveningOrders;

  return (
    <Stack gap="lg">
      <SimpleGrid cols={{ base: 1, md: 2 }} spacing="lg">

        {/* Per-shift volumes */}
        <Card withBorder padding="lg" radius="md" style={{ gridColumn: '1 / -1' }}>
          <Title order={5} mb="md">Daily Shipment Volume by Shift</Title>
          <SimpleGrid cols={{ base: 1, sm: 3 }} spacing="xl">
            {SHIFTS.map(shift => (
              <Stack key={shift.key} gap="xl">
                <Text fw={600} size="sm" c="blue.7">{shift.label} shift</Text>
                <SliderField
                  label="Inbound trucks"
                  value={schedule[shift.truckKey]}
                  onChange={v => update(shift.truckKey, v)}
                  min={0} max={15}
                />
                <SliderField
                  label="Outbound orders"
                  value={schedule[shift.orderKey]}
                  onChange={v => update(shift.orderKey, v)}
                  min={0} max={100}
                />
                <SliderField
                  label="Shipping waves"
                  value={schedule[shift.waveKey]}
                  onChange={v => update(shift.waveKey, v)}
                  min={1} max={6}
                />
              </Stack>
            ))}
          </SimpleGrid>

          <Divider my="md" />
          <Group gap="xl">
            <Group gap="xs">
              <Text size="sm" c="dimmed">Total trucks/day:</Text>
              <Text size="sm" fw={700}>{totalTrucks}</Text>
            </Group>
            <Group gap="xs">
              <Text size="sm" c="dimmed">Total orders/day:</Text>
              <Text size="sm" fw={700}>{totalOrders}</Text>
            </Group>
          </Group>
        </Card>

        {/* Package characteristics */}
        <Card withBorder padding="lg" radius="md">
          <Title order={5} mb="md">Package Characteristics</Title>
          <Stack gap="xl">
            <SliderField
              label="Avg packages per truck"
              description="Average inbound manifest size"
              value={schedule.manifestSizeAvg}
              onChange={v => update('manifestSizeAvg', v)}
              min={1} max={100}
            />
            <Stack gap={4}>
              <Group justify="space-between">
                <div>
                  <Text size="sm" fw={500}>Avg line items per order</Text>
                  <Text size="xs" c="dimmed">SKUs picked per outbound order</Text>
                </div>
                <NumberInput
                  value={schedule.linesPerOrder}
                  onChange={v => update('linesPerOrder', v)}
                  min={1} max={20} step={0.1} decimalScale={1}
                  size="xs" w={70} hideControls
                />
              </Group>
            </Stack>
          </Stack>
          <Divider my="md" />
          <Group justify="space-between">
            <Text size="sm" c="dimmed">Inbound units/day (est.)</Text>
            <Text size="sm" fw={600}>{(totalTrucks * schedule.manifestSizeAvg).toLocaleString()}</Text>
          </Group>
        </Card>

        {/* Daily summary table */}
        <Card withBorder padding="lg" radius="md">
          <Title order={5} mb="md">Daily Summary</Title>
          <Table striped withTableBorder fz="sm">
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Shift</Table.Th>
                <Table.Th ta="right">Trucks</Table.Th>
                <Table.Th ta="right">Orders</Table.Th>
                <Table.Th ta="right">Waves</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {SHIFTS.map(shift => (
                <Table.Tr key={shift.key}>
                  <Table.Td>{shift.label}</Table.Td>
                  <Table.Td ta="right">{schedule[shift.truckKey]}</Table.Td>
                  <Table.Td ta="right">{schedule[shift.orderKey]}</Table.Td>
                  <Table.Td ta="right">{schedule[shift.waveKey]}</Table.Td>
                </Table.Tr>
              ))}
              <Table.Tr fw={700}>
                <Table.Td>Total</Table.Td>
                <Table.Td ta="right">{totalTrucks}</Table.Td>
                <Table.Td ta="right">{totalOrders}</Table.Td>
                <Table.Td ta="right">—</Table.Td>
              </Table.Tr>
            </Table.Tbody>
          </Table>
        </Card>
      </SimpleGrid>

      <Group justify="space-between">
        <Button variant="default" size="md" onClick={onBack}>← Back</Button>
        <Button size="md" onClick={onNext}>Next: Review →</Button>
      </Group>
    </Stack>
  );
}
