bq mk --connection --location=us --project_id=your-project-id \
    --connection_type=CLOUD_RESOURCE met_data_conn

bq --location=US mk -d \
 --description "Met data for the adk hackathon" \
 met_data

bq show --connection your-project-id.us.met_data_conn