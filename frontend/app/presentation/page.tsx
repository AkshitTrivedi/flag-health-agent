import type { Metadata } from "next";
import { PresentationDeck } from "@/components/PresentationDeck";

export const metadata: Metadata = {
  title: "Presentation — Flag Health Agent (Toggle Wars)",
  description:
    "7-slide interactive architecture & story deck for Flag Health Agent before the live demo.",
};

export default function PresentationPage() {
  return <PresentationDeck />;
}
