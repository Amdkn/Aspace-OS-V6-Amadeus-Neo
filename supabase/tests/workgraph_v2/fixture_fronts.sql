-- Fixture CI : reproduit les 10 fronts V6-W01..W10 de la production (graph='work', kind='strategic_front')
-- plus un nœud non stratégique K-1 utilisé par le test T1. À exécuter APRÈS la migration stap001.
insert into aspace_v6.graph_node(id, graph, kind, label, status, source_ref)
select 'V6-W' || lpad(i::text, 2, '0'), 'work', 'strategic_front', 'front ' || i, 'proposed', 'https://chatgpt.com/c/ci-fixture'
from generate_series(1, 10) i;
insert into aspace_v6.graph_node(id, graph, kind, label, status, source_ref)
values ('K-1', 'knowledge', 'concept', 'nœud de test', 'proposed', 'ci-fixture');
