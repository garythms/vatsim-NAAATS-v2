<script lang="ts">
  // The page title, description and share tags that search engines read. They are in the page HTML (not added by script).
  export let title: string;
  export let description: string;
  export let path: string = "/";
  export let home: boolean = false;
  const site = "https://vnaaats.com";
  $: full = home ? title : title + " - vNAAATS";
</script>

<svelte:head>
  <title>{full}</title>
  <meta name="description" content={description} />
  <link rel="canonical" href={site + path} />
  <meta property="og:type" content="website" />
  <meta property="og:site_name" content="vNAAATS" />
  <meta property="og:title" content={full} />
  <meta property="og:description" content={description} />
  <meta property="og:url" content={site + path} />
  <meta property="og:image" content={site + "/icons/app-512.png"} />
  <meta name="twitter:card" content="summary" />
</svelte:head>
