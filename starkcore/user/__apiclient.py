from .__user import User


class ApiClient(User):
    """# ApiClient object
    The ApiClient object is an authentication entity for the SDK that
    represents your API Client credentials.
    All requests to the Stark Bank and Stark Infra API must be authenticated via an SDK user.
    ApiClients may be passed as the user parameter on each request or may be defined as
    the default user at the start (See README).
    If you are accessing a specific Workspace using ApiClient credentials, you should
    specify the workspace ID when building the ApiClient object or by request, using
    the ApiClient.replace(api_client, workspace_id) function, which creates a copy of the API Client
    object with the altered workspace ID.
    Requests are sent with the Access-Id "api-client/<id>" or, if the workspace_id is set,
    "api-client/<id>/workspace/<workspace_id>".
    ## Parameters (required):
    - id [string]: unique id required to identify the API Client. ex: "5656565656565656"
    - private_key [EllipticCurve.PrivateKey()]: PEM string of the private key linked to the API Client.
    - environment [string]: environment where the API Client is being used. ex: "sandbox" or "production"
    ## Parameters (optional):
    - workspace_id [string, default None]: unique id of the accessed Workspace, if any. ex: None or "4848484848484848"
    ## Attributes (return-only):
    - pem [string]: private key in pem format.
    """

    def __init__(self, id, environment, private_key, workspace_id=None):
        self.workspace_id = workspace_id

        User.__init__(
            self,
            id=id,
            private_key=private_key,
            environment=environment,
        )

    def access_id(self):
        if self.workspace_id:
            return "api-client/{id}/workspace/{workspace}".format(id=self.id, workspace=self.workspace_id)
        return "api-client/{id}".format(id=self.id)

    def replace(api_client, workspace_id):
        return ApiClient(
            id=api_client.id,
            environment=api_client.environment,
            private_key=api_client.pem,
            workspace_id=workspace_id,
        )
