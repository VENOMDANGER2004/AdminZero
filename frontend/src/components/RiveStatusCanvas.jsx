import { useRive, useStateMachineInput } from "@rive-app/react-canvas";
import { useEffect } from "react";

export default function RiveStatusCanvas({ src, value }) {
  const { rive, RiveComponent } = useRive({ src, stateMachines: "Status", autoplay: true });
  const input = useStateMachineInput(rive, "Status", "state");
  useEffect(() => {
    if (input) input.value = value;
  }, [input, value]);
  return <RiveComponent className="rive-status" aria-hidden="true" />;
}
