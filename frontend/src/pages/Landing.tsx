import { PageStyle } from "@/components/template/PageStyle";
import { useDcLogic } from "@/template/dcLogic";
import { LandingCss } from "@/template/css";
import { LandingLogic } from "@/template/Landing.logic";
import { LandingView } from "@/template/Landing.view";

/** The public landing page, running the template's own slider and feature tabs. */
export default function Landing() {
  const { vals } = useDcLogic(LandingLogic);
  return (
    <>
      <PageStyle css={LandingCss} />
      <LandingView v={vals} />
    </>
  );
}
