-- Retour arrière de la proposition WorkGraph V2. Ne touche pas STAP-001.
drop table if exists aspace_v6.mission_event, aspace_v6.mission_receipt, aspace_v6.mission_dependency, aspace_v6.mission;
drop function if exists aspace_v6.mission_front_guard(), aspace_v6.mission_state_guard(), aspace_v6.append_only(), aspace_v6.mission_emit();
