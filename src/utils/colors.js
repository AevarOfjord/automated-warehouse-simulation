export const COLORS = {
  floor: '#F5F5F0',
  wall: '#2C2C2A',
  aisle: '#E8E6DF',
  rack: '#D3D1C7',
  rackSlotEmpty: '#B4B2A9',
  inbound: '#27500A',
  outbound: '#0C447C',
  bufferRack: '#5F5E5A',
  panelBg: '#FFFBF2',
  panelBorder: '#D3C8B5',
  textPrimary: '#1A1A1A',
  textSecondary: '#5F5E5A',
  warning: '#C66A18',
  danger: '#B53939',
  success: '#237A57',
  highlight: '#D8A32C',
  truckDock: '#4b5a67',
  truckLaneDelivery: '#2e7043',
  truckLanePickup: '#0c447c',
  conveyor: '#8C7B5E',
  loopConveyor: '#6F7E63',
  bin: '#AD8B56',
  transferLane: '#6A7F9A',
  humanZone: '#D8C59A',
  robotZone: '#A3B8CC',
  exceptionArea: '#C47A5A',
  stationInterface: '#9E8EC2',
  robot0: '#D85A30',
  robot1: '#1D9E75',
  robot2: '#534AB7',
  robot3: '#B74A6C',
  robot4: '#247C99',
  robot5: '#CC7A22',
  robot6: '#2277A3',
  robot7: '#7B4DB3',
  robot8: '#2F8C4F',
  robot9: '#A34258',
  robot10: '#2F6EC8',
  robot11: '#8E5D2A',
};

export const ITEM_COLORS = {
  A: '#E24B4A',
  B: '#EF9F27',
  C: '#639922',
  D: '#378ADD',
  E: '#D85A30',
  F: '#1D9E75',
  G: '#534AB7',
  H: '#D4537E',
  I: '#888780',
  J: '#BA7517',
};

export const ROBOT_COLORS = [
  COLORS.robot0,
  COLORS.robot1,
  COLORS.robot2,
  COLORS.robot3,
  COLORS.robot4,
  COLORS.robot5,
  COLORS.robot6,
  COLORS.robot7,
  COLORS.robot8,
  COLORS.robot9,
  COLORS.robot10,
  COLORS.robot11,
];

export function darken(hexColor, amount = 0.2) {
  const value = hexColor.replace('#', '');
  const channels = [0, 2, 4].map((index) =>
    Math.max(0, Math.floor(parseInt(value.slice(index, index + 2), 16) * (1 - amount))),
  );

  return `#${channels.map((channel) => channel.toString(16).padStart(2, '0')).join('')}`;
}

export function withAlpha(hexColor, alpha) {
  const normalizedAlpha = Math.max(0, Math.min(1, alpha));
  const alphaHex = Math.round(normalizedAlpha * 255)
    .toString(16)
    .padStart(2, '0');
  return `${hexColor}${alphaHex}`;
}
