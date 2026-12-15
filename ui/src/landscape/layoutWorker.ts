import { type LayoutRequest, runSimulation } from "./layoutSimulation";

self.onmessage = (e: MessageEvent<LayoutRequest>) => {
  const positions = runSimulation(e.data);
  self.postMessage(positions, { transfer: [positions.buffer] });
};
