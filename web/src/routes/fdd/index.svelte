<script lang="ts">
  import "../../typescript/fdd/theme";
  import FDD from "./fdd.svelte";
  import FlightPlan from "./flight_plan.svelte";
  import Tracks from "./tracks.svelte";
  import Neighbours from "./neighbours.svelte";
  import NatTrakData from "./nattrak_data.svelte";
  import LoginModal from "./login_modal.svelte";
  import AppSetup from "./app_setup.svelte";
  import AppUpdate from "./app_update.svelte";
  import Welcome from "./welcome.svelte";
  import ClientChooser from "./client_chooser.svelte";
  import SystemsCheck from "./systems_check.svelte";
  import CpdlcPanel from "./cpdlc_panel.svelte";
  import SettingsPanel from "./settings_panel.svelte";
  import ReliefPanel from "./relief_panel.svelte";
  import CoachPanel from "./coach_panel.svelte";
  import { coachPrefill } from "../../typescript/fdd/coach";
  import WhatsNew from "./whats_new.svelte";
  import PosReports from "./pos_reports.svelte";
  import AcMenu from "./ac_menu.svelte";
  import LayoutChooser from "./layout_chooser.svelte";
  import { layout } from "../../typescript/fdd/layout";
  import PlanEdit from "./plan_edit.svelte";
  import { onMount } from "svelte";
  import { startPresence } from "../../typescript/fdd/presence";
  import * as site from "../../typescript/site"

  onMount(async () => {
    startPresence();
    try { const j = new URLSearchParams(location.search).get("join"); if (j) coachPrefill.set(j.slice(0, 12)); } catch (e) { /* no address to read */ }
    site.setTitle("Flight Data Display");
    document.body.style.opacity = "0%";

    // Called 300ms after mount
    setTimeout(() => {
        // Do this to hide the messy content organisation that happens at first load
        document.body.style.animation = "0.5s linear 0s fadein";
        document.body.style.opacity = "100%";
	  },300);
  });
</script>

<Welcome />
<ClientChooser />
<LayoutChooser />
<SystemsCheck />
<AppSetup />
<AppUpdate />
<LoginModal />
<WhatsNew />
<CpdlcPanel />
<SettingsPanel />
<ReliefPanel />
<CoachPanel />
<PosReports />
<AcMenu />
<PlanEdit />
<div class="fdd-consolas flex flex-1 min-h-0 overflow-hidden">
  <div class="flex flex-row {$layout === 'NEW' ? 'w-full' : 'w-3/5'} bg-blue-2 border-l-blue-10 border-t-blue-10 border-r-blue-3 border-b-blue-3 border-2">
    <FDD />
  </div>
  {#if $layout !== "NEW"}
  <div class="flex px-0.5 flex-col w-2/5 bg-blue-2 border-l-blue-10 border-t-blue-10 border-r-blue-3 border-b-blue-3 bg-screen border-2">
    <Neighbours />
    <FlightPlan />
    <NatTrakData />
    <Tracks />
  </div>
  {/if}
</div>
