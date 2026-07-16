package com.ssafy.api.response;

import com.fasterxml.jackson.annotation.JsonProperty;
import com.ssafy.db.entity.Conference;

import lombok.Builder;
import lombok.Getter;

@Getter
@Builder
public class ConferenceRes {
    private Long id;

    @JsonProperty("owner_id")
    private Long ownerId;

    @JsonProperty("conference_category")
    private Long conferenceCategory;

    @JsonProperty("thumbnail_url")
    private String thumbnailUrl;

    private String title;
    private String description;

    @JsonProperty("participant_count")
    private int participantCount;

    @JsonProperty("is_active")
    private Boolean isActive;

    public static ConferenceRes of(Conference conference, int participantCount) {
        return ConferenceRes.builder()
                .id(conference.getId())
                .ownerId(conference.getOwnerId())
                .conferenceCategory(conference.getConferenceCategory())
                .thumbnailUrl(conference.getThumbnailUrl())
                .title(conference.getTitle())
                .description(conference.getDescription())
                .participantCount(participantCount)
                .isActive(conference.getIsActive())
                .build();
    }
}
