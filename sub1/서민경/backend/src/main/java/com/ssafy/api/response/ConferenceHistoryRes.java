package com.ssafy.api.response;

import java.time.LocalDateTime;

import com.fasterxml.jackson.annotation.JsonProperty;

import lombok.Builder;
import lombok.Getter;

@Getter
@Builder
public class ConferenceHistoryRes {
    @JsonProperty("conference_id")
    private Long conferenceId;

    @JsonProperty("conference_title")
    private String conferenceTitle;

    private Integer action;

    @JsonProperty("inserted_time")
    private LocalDateTime insertedTime;
}
