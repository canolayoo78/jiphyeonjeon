/*
 * Decompiled with CFR 0.152.
 * 
 * Could not load the following classes:
 *  com.fasterxml.jackson.annotation.JsonProperty
 */
package com.ssafy.api.response;

import com.fasterxml.jackson.annotation.JsonProperty;
import java.time.LocalDateTime;

public class ConferenceHistoryRes {
    @JsonProperty(value="conference_id")
    private Long conferenceId;
    @JsonProperty(value="conference_title")
    private String conferenceTitle;
    private Integer action;
    @JsonProperty(value="inserted_time")
    private LocalDateTime insertedTime;

    ConferenceHistoryRes(Long conferenceId, String conferenceTitle, Integer action, LocalDateTime insertedTime) {
        this.conferenceId = conferenceId;
        this.conferenceTitle = conferenceTitle;
        this.action = action;
        this.insertedTime = insertedTime;
    }

    public static ConferenceHistoryResBuilder builder() {
        return new ConferenceHistoryResBuilder();
    }

    public Long getConferenceId() {
        return this.conferenceId;
    }

    public String getConferenceTitle() {
        return this.conferenceTitle;
    }

    public Integer getAction() {
        return this.action;
    }

    public LocalDateTime getInsertedTime() {
        return this.insertedTime;
    }

    public static class ConferenceHistoryResBuilder {
        private Long conferenceId;
        private String conferenceTitle;
        private Integer action;
        private LocalDateTime insertedTime;

        ConferenceHistoryResBuilder() {
        }

        @JsonProperty(value="conference_id")
        public ConferenceHistoryResBuilder conferenceId(Long conferenceId) {
            this.conferenceId = conferenceId;
            return this;
        }

        @JsonProperty(value="conference_title")
        public ConferenceHistoryResBuilder conferenceTitle(String conferenceTitle) {
            this.conferenceTitle = conferenceTitle;
            return this;
        }

        public ConferenceHistoryResBuilder action(Integer action) {
            this.action = action;
            return this;
        }

        @JsonProperty(value="inserted_time")
        public ConferenceHistoryResBuilder insertedTime(LocalDateTime insertedTime) {
            this.insertedTime = insertedTime;
            return this;
        }

        public ConferenceHistoryRes build() {
            return new ConferenceHistoryRes(this.conferenceId, this.conferenceTitle, this.action, this.insertedTime);
        }

        public String toString() {
            return "ConferenceHistoryRes.ConferenceHistoryResBuilder(conferenceId=" + this.conferenceId + ", conferenceTitle=" + this.conferenceTitle + ", action=" + this.action + ", insertedTime=" + String.valueOf(this.insertedTime) + ")";
        }
    }
}

