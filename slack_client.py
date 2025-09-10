from __future__ import annotations
from typing import List, Optional
import logging
import httpx
from pydantic import BaseModel, Field

# Configure logger
logger = logging.getLogger(__name__)

class SlackAPIError(Exception):
    """Exception raised when Slack API returns an error"""
    def __init__(self, message: str, error_code: str = None, response: dict = None):
        self.message = message
        self.error_code = error_code
        self.response = response
        super().__init__(self.message)


# --- Slack-safe models ------------------------------------------------------
class Profile(BaseModel):
    """
    Represents a Slack user profile. Slack may omit first_name/last_name and
    several other fields depending on workspace settings & privacy.
    Make everything optional and ignore unknown fields from Slack.
    """
    phone: Optional[str] = Field(default=None, description="User's phone number")
    real_name: Optional[str] = Field(default=None, description="User's real name")
    display_name: Optional[str] = Field(default=None, description="User's display name")
    email: Optional[str] = Field(default=None, description="User's email address")
    huddle_state: Optional[str] = Field(default=None, description="User's huddle state")
    huddle_state_expiration_ts: Optional[int] = Field(default=None, description="Expiration timestamp for huddle state")
    first_name: Optional[str] = Field(default=None, description="User's first name")
    last_name: Optional[str] = Field(default=None, description="User's last name")
    team: Optional[str] = Field(default=None, description="User's team ID")

    class Config:
        extra = "ignore"  # tolerate any extra fields Slack may add


class User(BaseModel):
    """
    Represents a Slack user with comprehensive details.
    Many fields can be absent depending on admin settings; mark optional.
    """
    id: str = Field(description="User's unique identifier")
    team_id: Optional[str] = Field(default=None, description="User's team ID")
    name: Optional[str] = Field(default=None, description="User's name in Slack")
    deleted: Optional[bool] = Field(default=None, description="Whether the user has been deleted")
    color: Optional[str] = Field(default=None, description="User's color preference")
    real_name: Optional[str] = Field(default=None, description="User's real name")
    tz: Optional[str] = Field(default=None, description="User's timezone")
    tz_label: Optional[str] = Field(default=None, description="User's timezone label")
    tz_offset: Optional[int] = Field(default=None, description="User's timezone offset")
    profile: Profile = Field(default_factory=Profile, description="User's profile details")
    is_admin: Optional[bool] = Field(default=None, description="Whether the user is an admin")
    is_owner: Optional[bool] = Field(default=None, description="Whether the user is a workspace owner")
    is_primary_owner: Optional[bool] = Field(default=None, description="Whether the user is the primary workspace owner")
    is_restricted: Optional[bool] = Field(default=None, description="Whether the user has restricted access")
    is_ultra_restricted: Optional[bool] = Field(default=None, description="Whether the user has ultra restricted access")
    is_bot: Optional[bool] = Field(default=None, description="Whether the user is a bot")
    is_app_user: Optional[bool] = Field(default=None, description="Whether the user is an application user")
    updated: Optional[int] = Field(default=None, description="Last updated timestamp")
    is_email_confirmed: Optional[bool] = Field(default=None, description="Whether the user's email is confirmed")
    who_can_share_contact_card: Optional[str] = Field(default=None, description="Who can share this user's contact card")

    class Config:
        extra = "ignore"

    @property
    def safe_display_name(self) -> str:
        """
        A robust display name that falls back across several fields.
        """
        p = self.profile or Profile()
        return (
            (p.display_name or "").strip()
            or (p.real_name or "").strip()
            or (self.real_name or "").strip()
            or (self.name or "").strip()
            or (p.email.split("@", 1)[0] if p.email else "")
            or self.id
        )


class SlackClient(httpx.AsyncClient):
    """
    Client for interacting with the Slack API using async HTTP requests.
    Handles user lookup and user group management.
    """
    bot_token: str
    base_api_url: str = "https://slack.com/api"
    timeout_seconds: int = 30

    def __init__(self, bot_token: str, base_url: str = None, timeout: int = None) -> None:
        """
        Initialize the Slack client with authentication token and optional configuration.
        """
        self.bot_token = bot_token
        if base_url:
            self.base_api_url = base_url
        if timeout:
            self.timeout_seconds = timeout

        logger.info(f"Initializing Slack client with base URL: {self.base_api_url}")
        super().__init__(
            auth=self.auth,
            base_url=self.base_api_url,
            timeout=httpx.Timeout(self.timeout_seconds)
        )

    def auth(self, request: httpx.Request) -> httpx.Request:
        """
        Add authentication header to outgoing requests.
        """
        request.headers["Authorization"] = f"Bearer {self.bot_token}"
        return request

    async def get_user_by_email(self, email: str) -> User:
        """
        Look up a Slack user by their email address. Returns a tolerant User model.
        """
        logger.debug(f"Looking up Slack user with email: {email}")
        try:
            response = await self.get("/users.lookupByEmail", params={"email": email})
            resp_data = response.json()

            if not resp_data.get("ok", False):
                error_msg = resp_data.get("error", "Unknown error")
                logger.error(f"Failed to look up user by email: {error_msg}, email: {email}")
                raise SlackAPIError(
                    f"Failed to look up user by email: {error_msg}",
                    error_code=error_msg,
                    response=resp_data
                )

            # Use tolerant model so missing first_name/last_name don't crash.
            return User(**resp_data["user"])
        except httpx.HTTPError as e:
            logger.exception(f"HTTP error when looking up user by email: {e}")
            raise SlackAPIError(f"HTTP error when looking up user by email: {str(e)}")

    async def update_user_group(self, groupid: str, user_ids: List[str]) -> None:
        """
        Update the members of a Slack user group.
        """
        logger.info(f"Updating user group {groupid} with {len(user_ids)} members")

        headers = {"Content-Type": "application/json; charset=utf-8"}

        try:
            # Slack API expects a comma-separated string for users; json works with strings.
            users_csv = ",".join(user_ids)
            response = await self.post(
                "/usergroups.users.update",
                json={
                    "usergroup": groupid,
                    "users": users_csv,
                },
                headers=headers,
            )
            resp_data = response.json()

            if not resp_data.get("ok", False):
                error_msg = resp_data.get("error", "Unknown error")
                logger.error(f"Failed to update user group: {error_msg}")
                raise SlackAPIError(
                    f"Failed to update user group: {error_msg}",
                    error_code=error_msg,
                    response=resp_data
                )

            logger.info(f"Successfully updated user group {groupid}")
            return
        except httpx.HTTPError as e:
            logger.exception(f"HTTP error when updating user group: {e}")
            raise SlackAPIError(f"HTTP error when updating user group: {str(e)}")

    async def set_channel_topic(self, channel_id: str, topic: str) -> None:
        """
        Set the topic for a Slack channel.
        """
        logger.info(f"Updating channel {channel_id} topic")

        headers = {"Content-Type": "application/json; charset=utf-8"}

        try:
            response = await self.post(
                "/conversations.setTopic",
                json={
                    "channel": channel_id,
                    "topic": topic,
                },
                headers=headers,
            )
            resp_data = response.json()

            if not resp_data.get("ok", False):
                error_msg = resp_data.get("error", "Unknown error")
                logger.error(f"Failed to set channel topic: {error_msg}")
                raise SlackAPIError(
                    f"Failed to set channel topic: {error_msg}",
                    error_code=error_msg,
                    response=resp_data
                )

            logger.info(f"Successfully updated channel {channel_id} topic")
            return
        except httpx.HTTPError as e:
            logger.exception(f"HTTP error when setting channel topic: {e}")
            raise SlackAPIError(f"HTTP error when setting channel topic: {str(e)}")

    async def get_channel_topic(self, channel_id: str) -> str:
        """
        Get the current topic for a Slack channel.
        """
        logger.debug(f"Getting current topic for channel {channel_id}")

        try:
            response = await self.get("/conversations.info", params={"channel": channel_id})
            resp_data = response.json()

            if not resp_data.get("ok", False):
                error_msg = resp_data.get("error", "Unknown error")
                logger.error(f"Failed to get channel info: {error_msg}")
                raise SlackAPIError(
                    f"Failed to get channel info: {error_msg}",
                    error_code=error_msg,
                    response=resp_data
                )

            # Get the topic from channel info, default to empty string if not set
            channel_topic = resp_data.get("channel", {}).get("topic", {}).get("value", "")
            logger.debug(f"Current topic for channel {channel_id}: {channel_topic}")
            return channel_topic

        except httpx.HTTPError as e:
            logger.exception(f"HTTP error when getting channel topic: {e}")
            raise SlackAPIError(f"HTTP error when getting channel topic: {str(e)}")