import React from "react";
import flagsmith from "@flagsmith/flagsmith";

export interface SignupButtonProps {
  onClick: () => void;
}

export function SignupButton({ onClick }: SignupButtonProps) {
  // Deliberate bug (C2): plain getValue does not record $flag_exposure.
  const ctaLabel = String(
    flagsmith.getExperimentFlag("signup_cta_copy") ?? "Get started"
  );

  return (
    <button type="button" onClick={onClick} className="signup-cta-btn">
      {ctaLabel}
    </button>
  );
}
