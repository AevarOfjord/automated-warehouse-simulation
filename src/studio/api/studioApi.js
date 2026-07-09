const BASE_URL = import.meta.env?.VITE_API_URL ?? 'http://127.0.0.1:8000';

export async function validateCustomerInput(payload) {
  const res = await fetch(`${BASE_URL}/studio/validate`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(`Validation failed: ${res.status}`);
  return res.json();
}

export async function runStudioAnalysis(payload) {
  const res = await fetch(`${BASE_URL}/studio/analyze`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(`Analysis failed: ${res.status}`);
  return res.json();
}

export async function getStudioSession(sessionId) {
  const res = await fetch(`${BASE_URL}/studio/session/${sessionId}`);
  if (res.status === 404) return { status: 'not_found' };
  if (!res.ok) throw new Error(`Session fetch failed: ${res.status}`);
  return res.json();
}

/** Build a CustomerInput payload from wizard state. */
export function buildCustomerInput(facility, schedule, sessionId = null) {
  return {
    facility,
    schedule: {
      shifts: [
        {
          shift_name: 'morning',
          inbound_trucks: schedule.morningTrucks,
          inbound_manifest_size_avg: schedule.manifestSizeAvg,
          outbound_orders: schedule.morningOrders,
          outbound_lines_per_order_avg: schedule.linesPerOrder,
          shipping_waves: schedule.morningWaves,
        },
        {
          shift_name: 'day',
          inbound_trucks: schedule.dayTrucks,
          inbound_manifest_size_avg: schedule.manifestSizeAvg,
          outbound_orders: schedule.dayOrders,
          outbound_lines_per_order_avg: schedule.linesPerOrder,
          shipping_waves: schedule.dayWaves,
        },
        {
          shift_name: 'evening',
          inbound_trucks: schedule.eveningTrucks,
          inbound_manifest_size_avg: schedule.manifestSizeAvg,
          outbound_orders: schedule.eveningOrders,
          outbound_lines_per_order_avg: schedule.linesPerOrder,
          shipping_waves: schedule.eveningWaves,
        },
      ],
      inbound_mean_seconds: 5.5,
      outbound_mean_seconds: 4.5,
    },
    session_id: sessionId,
  };
}
