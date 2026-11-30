SELECT EXISTS (
    SELECT FROM pg_namespace WHERE nspname NOT IN
        ('public', 'information_schema', 'pg_catalog')
        AND nspname !~ '^pg_(toast|temp)'
    UNION ALL SELECT FROM pg_largeobject_metadata
    UNION ALL SELECT FROM pg_extension
        WHERE extname NOT IN ('plpgsql', 'vector')
    UNION ALL SELECT FROM pg_depend d
        WHERE d.refclassid = 'pg_namespace'::regclass
        AND d.refobjid = 'public'::regnamespace
        AND d.classid <> 'pg_extension'::regclass
        AND NOT EXISTS (
            SELECT FROM pg_depend member
            WHERE member.classid = d.classid
            AND member.objid = d.objid AND member.deptype = 'e'
            AND member.refclassid = 'pg_extension'::regclass
        )
)
