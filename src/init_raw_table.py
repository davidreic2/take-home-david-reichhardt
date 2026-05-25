"""Create the raw_events table in our BigQuery dataset.

Reads the schema from the public GA4 dataset, converts event_date from STRING
to DATE (so we can partition by it), adds two metadata columns, and creates
the destination table with partitioning + clustering.

Idempotent: safe to run multiple times. Uses exists_ok=True.
"""

from google.cloud import bigquery

from src.auth import get_credentials


# Our project
PROJECT = "powerads-2026"
DATASET_RAW = "takehome_de_raw"
TABLE_RAW = "raw_events"

# Reference table in the public dataset. All 92 events_YYYYMMDD tables
# share the same schema, so we only need to read one.
SOURCE_PROJECT = "bigquery-public-data"
SOURCE_DATASET = "ga4_obfuscated_sample_ecommerce"
SOURCE_TABLE = "events_20210131"


def main():
    client = bigquery.Client(project=PROJECT, credentials=get_credentials())

    # 1. Read schema from the reference table
    source_ref = f"{SOURCE_PROJECT}.{SOURCE_DATASET}.{SOURCE_TABLE}"
    source_table = client.get_table(source_ref)
    print(f"Source: {source_ref}")
    print(f"  top-level fields: {len(source_table.schema)}")

    # 2. Copy schema, replacing event_date STRING with DATE
    new_schema = []
    for field in source_table.schema:
        if field.name == "event_date":
            new_schema.append(
                bigquery.SchemaField("event_date", "DATE", mode="REQUIRED")
            )
        else:
            new_schema.append(field)

    # 3. Add our metadata columns
    new_schema.append(
        bigquery.SchemaField(
            "source_table_suffix",
            "STRING",
            mode="REQUIRED",
            description="Suffix of the source shard (e.g. '20210131')",
        )
    )
    new_schema.append(
        bigquery.SchemaField(
            "ingestion_ts",
            "TIMESTAMP",
            mode="REQUIRED",
            description="UTC timestamp when this row was ingested",
        )
    )

    # 4. Build the Table object with partition + cluster
    target_ref = f"{PROJECT}.{DATASET_RAW}.{TABLE_RAW}"
    table = bigquery.Table(target_ref, schema=new_schema)
    table.time_partitioning = bigquery.TimePartitioning(
        type_=bigquery.TimePartitioningType.DAY,
        field="event_date",
    )
    table.clustering_fields = ["event_name"]
    table.description = (
        "Raw GA4 events ingested from "
        "bigquery-public-data.ga4_obfuscated_sample_ecommerce. "
        "Nested schema preserved. Partitioned by event_date, clustered by event_name."
    )

    # 5. Create. exists_ok=True makes it idempotent (no error if already exists).
    created = client.create_table(table, exists_ok=True)

    print(f"\nTable: {created.full_table_id}")
    print(f"  partition: {created.time_partitioning.field}")
    print(f"  cluster:   {created.clustering_fields}")
    print(f"  fields:    {len(created.schema)}")


if __name__ == "__main__":
    main()
