import {
  Grid,
  Card,
  Title,
  Text,
  Slider,
  NumberInput,
  Group,
  Button,
  Stack,
  Divider,
  SimpleGrid,
} from '@mantine/core';

function SliderField({ label, description, value, onChange, min, max, step = 1, marks }) {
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
        marks={marks}
        label={null}
      />
    </Stack>
  );
}

export function FacilityInputStep({ facility, onChange, onNext }) {
  function update(key, value) {
    onChange({ ...facility, [key]: value });
  }

  const floorSqft = Math.round(facility.grid_width * facility.grid_height * facility.cell_size_ft ** 2);
  const totalSlots = facility.rack_count * facility.slots_per_rack;

  return (
    <Stack gap="lg">
      <SimpleGrid cols={{ base: 1, md: 2 }} spacing="lg">

        {/* Footprint */}
        <Card withBorder padding="lg" radius="md">
          <Title order={5} mb="md">Warehouse Footprint</Title>
          <Stack gap="xl">
            <SliderField
              label="Grid width (cells)"
              description={`${facility.grid_width * facility.cell_size_ft} ft`}
              value={facility.grid_width}
              onChange={v => update('grid_width', v)}
              min={10} max={100}
            />
            <SliderField
              label="Grid height (cells)"
              description={`${facility.grid_height * facility.cell_size_ft} ft`}
              value={facility.grid_height}
              onChange={v => update('grid_height', v)}
              min={10} max={100}
            />
            <SliderField
              label="Cell size (ft)"
              value={facility.cell_size_ft}
              onChange={v => update('cell_size_ft', v)}
              min={4} max={16} step={0.5}
            />
          </Stack>
          <Divider my="md" />
          <Group justify="space-between">
            <Text size="sm" c="dimmed">Total floor area</Text>
            <Text size="sm" fw={600}>{floorSqft.toLocaleString()} sq ft</Text>
          </Group>
        </Card>

        {/* Storage */}
        <Card withBorder padding="lg" radius="md">
          <Title order={5} mb="md">Storage Configuration</Title>
          <Stack gap="xl">
            <SliderField
              label="Number of racks"
              value={facility.rack_count}
              onChange={v => update('rack_count', v)}
              min={4} max={100}
            />
            <SliderField
              label="Slots per rack"
              value={facility.slots_per_rack}
              onChange={v => update('slots_per_rack', v)}
              min={1} max={20}
            />
            <SliderField
              label="Rack levels (aisle groups)"
              value={facility.rack_levels}
              onChange={v => update('rack_levels', v)}
              min={1} max={6}
            />
          </Stack>
          <Divider my="md" />
          <Group justify="space-between">
            <Text size="sm" c="dimmed">Total storage slots</Text>
            <Text size="sm" fw={600}>{totalSlots.toLocaleString()}</Text>
          </Group>
        </Card>

        {/* Docks */}
        <Card withBorder padding="lg" radius="md">
          <Title order={5} mb="md">Loading Docks</Title>
          <Stack gap="xl">
            <SliderField
              label="Receiving docks (inbound)"
              value={facility.receiving_dock_count}
              onChange={v => update('receiving_dock_count', v)}
              min={1} max={10}
            />
            <SliderField
              label="Shipping docks (outbound)"
              value={facility.shipping_dock_count}
              onChange={v => update('shipping_dock_count', v)}
              min={1} max={10}
            />
          </Stack>
        </Card>

        {/* Labor */}
        <Card withBorder padding="lg" radius="md">
          <Title order={5} mb="md">Current Manual Labor</Title>
          <Text size="xs" c="dimmed" mb="md">
            Used to calculate your manual baseline and labor savings.
          </Text>
          <Stack gap="xl">
            <SliderField
              label="Pickers"
              value={facility.picker_count}
              onChange={v => update('picker_count', v)}
              min={1} max={50}
            />
            <SliderField
              label="Receivers"
              value={facility.receiver_count}
              onChange={v => update('receiver_count', v)}
              min={1} max={20}
            />
            <SliderField
              label="Pack station workers"
              value={facility.packer_count}
              onChange={v => update('packer_count', v)}
              min={1} max={20}
            />
          </Stack>
          <Divider my="md" />
          <Group justify="space-between">
            <Text size="sm" c="dimmed">Hourly labor cost (fully loaded)</Text>
            <NumberInput
              value={facility.labor_cost_per_hour_usd}
              onChange={v => update('labor_cost_per_hour_usd', v)}
              prefix="$"
              min={10} max={100}
              step={0.5}
              size="xs"
              w={90}
              hideControls
            />
          </Group>
        </Card>
      </SimpleGrid>

      <Group justify="flex-end">
        <Button size="md" onClick={onNext}>
          Next: Schedule →
        </Button>
      </Group>
    </Stack>
  );
}
