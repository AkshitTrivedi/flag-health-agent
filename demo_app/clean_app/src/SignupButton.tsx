import React from "react";
import { useExperiment } from "@flagsmith/flagsmith/react";

export interface SignupButtonProps {
  onClick: () => void;
}

export function SignupButton({ onClick }: SignupButtonProps) {
  const experimentFlag = useExperiment("signup_cta_copy");
  const ctaLabel = String(experimentFlag?.value ?? "Get started");

  return (
    <button type="button" onClick={onClick} className="signup-cta-btn">
      {ctaLabel}
    </button>
  );
}
