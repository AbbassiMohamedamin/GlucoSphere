// The template's own page logic is plain JavaScript (see tools/template_to_tsx.py).
declare module "@/template/Game.logic" {
  import { DCLogic } from "@/template/dcLogic";
  export class GameLogic extends DCLogic {}
}
declare module "@/template/Landing.logic" {
  import { DCLogic } from "@/template/dcLogic";
  export class LandingLogic extends DCLogic {}
}
