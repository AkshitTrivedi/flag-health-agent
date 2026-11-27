import flagsmith from "@flagsmith/flagsmith";

export async function handleSignupSubmit(email: string): Promise<void> {
  if (!email.includes("@")) {
    throw new Error("Invalid email address");
  }

  await flagsmith.trackEvent("signup_completed", { value: 1 });
}
