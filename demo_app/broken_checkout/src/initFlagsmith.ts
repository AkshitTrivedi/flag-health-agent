import flagsmith from "@flagsmith/flagsmith";

export async function initCheckoutFlagsmith(userId: string): Promise<void> {
  const environmentID =
    process.env.NEXT_PUBLIC_FLAGSMITH_ENV_ID ?? "ser-demo-broken-signup";

  await flagsmith.init({
    environmentID,
    enableEvents: false,
  });

  await flagsmith.identify(userId);
}
