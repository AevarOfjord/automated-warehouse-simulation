import { useState } from 'react';
import {
  AppShell,
  Container,
  Stepper,
  Title,
  Text,
  Group,
  Box,
} from '@mantine/core';
import { FacilityInputStep } from './steps/FacilityInputStep.jsx';
import { ScheduleInputStep } from './steps/ScheduleInputStep.jsx';
import { ReviewStep } from './steps/ReviewStep.jsx';
import { StudioResultsPage } from './results/StudioResultsPage.jsx';
import { buildCustomerInput, runStudioAnalysis } from './api/studioApi.js';

const DEMO_URL = import.meta.env?.VITE_DEMO_URL ?? '/Automated-Warehouse/demo.html';

const DEFAULT_FACILITY = {
  grid_width: 36,
  grid_height: 27,
  cell_size_ft: 8.0,
  rack_count: 18,
  rack_levels: 3,
  slots_per_rack: 5,
  receiving_dock_count: 2,
  shipping_dock_count: 2,
  picker_count: 4,
  receiver_count: 2,
  packer_count: 2,
  shipper_count: 1,
  sku_count: 10,
  sku_velocity_distribution: [],
  labor_cost_per_hour_usd: 22.0,
  operating_hours_per_day: 16.0,
  days_per_year: 250.0,
  avg_order_value_usd: 85.0,
  robot_count: 0,
};

const DEFAULT_SCHEDULE = {
  morningTrucks: 2,
  dayTrucks: 3,
  eveningTrucks: 2,
  morningOrders: 8,
  dayOrders: 10,
  eveningOrders: 9,
  morningWaves: 1,
  dayWaves: 2,
  eveningWaves: 2,
  manifestSizeAvg: 11,
  linesPerOrder: 1.8,
};

export function StudioApp() {
  const [step, setStep] = useState(0);
  const [facility, setFacility] = useState(DEFAULT_FACILITY);
  const [schedule, setSchedule] = useState(DEFAULT_SCHEDULE);
  const [results, setResults] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  async function handleRunAnalysis() {
    setLoading(true);
    setError(null);
    try {
      const payload = buildCustomerInput(facility, schedule);
      const data = await runStudioAnalysis(payload);
      setResults(data);
      setStep(3);
    } catch (err) {
      setError(err.message ?? 'Analysis failed. Is the backend running?');
    } finally {
      setLoading(false);
    }
  }

  function handleReset() {
    setResults(null);
    setStep(0);
    setError(null);
  }

  if (step === 3 && results) {
    return <StudioResultsPage results={results} onReset={handleReset} demoUrl={DEMO_URL} />;
  }

  return (
    <AppShell header={{ height: 60 }} padding="md">
      <AppShell.Header>
        <Group h="100%" px="md" justify="space-between">
          <Group gap="xs">
            <Text fw={700} size="lg" c="blue.7">Warehouse Automation Studio</Text>
            <Text size="sm" c="dimmed">by your company</Text>
          </Group>
          <Text
            component="a"
            href={DEMO_URL}
            size="sm"
            c="blue"
            style={{ textDecoration: 'none' }}
          >
            Live Demo →
          </Text>
        </Group>
      </AppShell.Header>

      <AppShell.Main>
        <Container size="lg" py="xl">
          <Box mb="xl" ta="center">
            <Title order={2} mb="xs">See your warehouse — automated</Title>
            <Text c="dimmed" maw={560} mx="auto">
              Enter your facility details and daily shipment schedule. We'll run your
              operation through our simulation and show you exactly what automation
              delivers: throughput gains, cost savings, and payback period.
            </Text>
          </Box>

          <Stepper active={step} mb="xl" onStepClick={setStep}>
            <Stepper.Step label="Facility" description="Size & staffing" />
            <Stepper.Step label="Schedule" description="Inbound & outbound" />
            <Stepper.Step label="Review" description="Confirm & run" />
          </Stepper>

          {step === 0 && (
            <FacilityInputStep
              facility={facility}
              onChange={setFacility}
              onNext={() => setStep(1)}
            />
          )}
          {step === 1 && (
            <ScheduleInputStep
              schedule={schedule}
              onChange={setSchedule}
              onBack={() => setStep(0)}
              onNext={() => setStep(2)}
            />
          )}
          {step === 2 && (
            <ReviewStep
              facility={facility}
              schedule={schedule}
              loading={loading}
              error={error}
              onBack={() => setStep(1)}
              onRun={handleRunAnalysis}
            />
          )}
        </Container>
      </AppShell.Main>
    </AppShell>
  );
}
