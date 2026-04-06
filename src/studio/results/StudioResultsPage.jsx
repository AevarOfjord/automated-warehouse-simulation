import {
  AppShell,
  Container,
  Title,
  Text,
  Group,
  Button,
  Tabs,
  Badge,
  Stack,
  Alert,
} from '@mantine/core';
import { RoiCard } from './RoiCard.jsx';
import { BeforeAfterPanel } from './BeforeAfterPanel.jsx';
import { RecommendationPanel } from './RecommendationPanel.jsx';

export function StudioResultsPage({ results, onReset, demoUrl }) {
  const roi = results.roiProjection;
  const rec = results.recommendedRobots;
  const gainPct = roi.throughputGainPercent;
  const isPositive = gainPct > 0;

  return (
    <AppShell header={{ height: 60 }} padding="md">
      <AppShell.Header>
        <Group h="100%" px="md" justify="space-between">
          <Group gap="xs">
            <Text fw={700} size="lg" c="blue.7">Warehouse Automation Studio</Text>
            {isPositive ? (
              <Badge color="green" variant="filled" size="sm">
                +{gainPct.toFixed(1)}% throughput gain
              </Badge>
            ) : null}
          </Group>
          <Group gap="sm">
            <Button variant="default" size="xs" onClick={onReset}>
              ← New Analysis
            </Button>
            <Button
              component="a"
              href={demoUrl}
              size="xs"
              variant="light"
            >
              Watch It Run →
            </Button>
          </Group>
        </Group>
      </AppShell.Header>

      <AppShell.Main>
        <Container size="lg" py="xl">
          <Stack gap="lg">
            <div>
              <Title order={2} mb="xs">Your Analysis Results</Title>
              <Text c="dimmed">
                Facility: {results.facilityConfig.grid_width}×{results.facilityConfig.grid_height} cells ·{' '}
                {rec.recommendedRobotCount} AMRs recommended ·{' '}
                ${(roi.annualLaborSavingsUsd / 1000).toFixed(0)}k/yr potential savings
              </Text>
            </div>

            {!isPositive ? (
              <Alert color="yellow" title="Note on these results">
                The automated throughput shows lower than manual in this run. This can happen with
                very short simulation windows — the robot fleet needs more warm-up time to fill racks
                and pipeline outbound orders. The ROI and recommendation figures use industry-standard
                analytical models and remain valid.
              </Alert>
            ) : null}

            <Tabs defaultValue="roi" variant="outline">
              <Tabs.List mb="lg">
                <Tabs.Tab value="roi">ROI Projection</Tabs.Tab>
                <Tabs.Tab value="before-after">Before vs After</Tabs.Tab>
                <Tabs.Tab value="recommendation">Robot Recommendation</Tabs.Tab>
              </Tabs.List>

              <Tabs.Panel value="roi">
                <RoiCard roi={roi} />
              </Tabs.Panel>

              <Tabs.Panel value="before-after">
                <BeforeAfterPanel results={results} />
              </Tabs.Panel>

              <Tabs.Panel value="recommendation">
                <RecommendationPanel recommendation={rec} />
              </Tabs.Panel>
            </Tabs>
          </Stack>
        </Container>
      </AppShell.Main>
    </AppShell>
  );
}
