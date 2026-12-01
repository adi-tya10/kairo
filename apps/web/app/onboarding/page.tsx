import { redirect } from "next/navigation";

export default function OnboardingPage() {
  redirect("/download?onboarding=true");
}
