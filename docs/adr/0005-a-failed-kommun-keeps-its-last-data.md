# ADR-0005: A Kommun whose fetch fails keeps its last data

**Decision:** When fetching a Kommun fails, the nightly run MUST keep that Kommun's data from the last successful fetch and its Senast hämtad date, and MUST still update every other Kommun.

**Reason:** Failing the whole run on any error was weighed and lost: some of 53 municipal sites will be down on any given night, and one flaky site would stop the data for all the others. Writing an empty result for the Kommun lost too, since it would look like the Kommun removed everything.

**Consequence:** Each Kommun carries its own Senast hämtad date, and the page shows it. The run as a whole is marked failed only when more than a third of the Kommuner fail, so an error email means something is broadly wrong. A Kommun stuck on an old date is visible on the page, not hidden.

**Date:** 2026-12-05
