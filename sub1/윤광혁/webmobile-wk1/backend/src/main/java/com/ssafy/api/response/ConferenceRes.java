/*
 * Decompiled with CFR 0.152.
 * 
 * Could not load the following classes:
 *  com.fasterxml.jackson.annotation.JsonProperty
 */
package com.ssafy.api.response;

import com.fasterxml.jackson.annotation.JsonProperty;
import com.ssafy.db.entity.Conference;

public class ConferenceRes {
    private Long id;
    @JsonProperty(value="owner_id")
    private Long ownerId;
    @JsonProperty(value="conference_category")
    private Long conferenceCategory;
    @JsonProperty(value="thumbnail_url")
    private String thumbnailUrl;
    private String title;
    private String description;
    @JsonProperty(value="participant_count")
    private int participantCount;
    @JsonProperty(value="is_active")
    private Boolean isActive;

    public static ConferenceRes of(Conference conference, int participantCount) {
        return ConferenceRes.builder().id(conference.getId()).ownerId(conference.getOwnerId()).conferenceCategory(conference.getConferenceCategory()).thumbnailUrl(conference.getThumbnailUrl()).title(conference.getTitle()).description(conference.getDescription()).participantCount(participantCount).isActive(conference.getIsActive()).build();
    }

    ConferenceRes(Long id, Long ownerId, Long conferenceCategory, String thumbnailUrl, String title, String description, int participantCount, Boolean isActive) {
        this.id = id;
        this.ownerId = ownerId;
        this.conferenceCategory = conferenceCategory;
        this.thumbnailUrl = thumbnailUrl;
        this.title = title;
        this.description = description;
        this.participantCount = participantCount;
        this.isActive = isActive;
    }

    public static ConferenceResBuilder builder() {
        return new ConferenceResBuilder();
    }

    public Long getId() {
        return this.id;
    }

    public Long getOwnerId() {
        return this.ownerId;
    }

    public Long getConferenceCategory() {
        return this.conferenceCategory;
    }

    public String getThumbnailUrl() {
        return this.thumbnailUrl;
    }

    public String getTitle() {
        return this.title;
    }

    public String getDescription() {
        return this.description;
    }

    public int getParticipantCount() {
        return this.participantCount;
    }

    public Boolean getIsActive() {
        return this.isActive;
    }

    public static class ConferenceResBuilder {
        private Long id;
        private Long ownerId;
        private Long conferenceCategory;
        private String thumbnailUrl;
        private String title;
        private String description;
        private int participantCount;
        private Boolean isActive;

        ConferenceResBuilder() {
        }

        public ConferenceResBuilder id(Long id) {
            this.id = id;
            return this;
        }

        @JsonProperty(value="owner_id")
        public ConferenceResBuilder ownerId(Long ownerId) {
            this.ownerId = ownerId;
            return this;
        }

        @JsonProperty(value="conference_category")
        public ConferenceResBuilder conferenceCategory(Long conferenceCategory) {
            this.conferenceCategory = conferenceCategory;
            return this;
        }

        @JsonProperty(value="thumbnail_url")
        public ConferenceResBuilder thumbnailUrl(String thumbnailUrl) {
            this.thumbnailUrl = thumbnailUrl;
            return this;
        }

        public ConferenceResBuilder title(String title) {
            this.title = title;
            return this;
        }

        public ConferenceResBuilder description(String description) {
            this.description = description;
            return this;
        }

        @JsonProperty(value="participant_count")
        public ConferenceResBuilder participantCount(int participantCount) {
            this.participantCount = participantCount;
            return this;
        }

        @JsonProperty(value="is_active")
        public ConferenceResBuilder isActive(Boolean isActive) {
            this.isActive = isActive;
            return this;
        }

        public ConferenceRes build() {
            return new ConferenceRes(this.id, this.ownerId, this.conferenceCategory, this.thumbnailUrl, this.title, this.description, this.participantCount, this.isActive);
        }

        public String toString() {
            return "ConferenceRes.ConferenceResBuilder(id=" + this.id + ", ownerId=" + this.ownerId + ", conferenceCategory=" + this.conferenceCategory + ", thumbnailUrl=" + this.thumbnailUrl + ", title=" + this.title + ", description=" + this.description + ", participantCount=" + this.participantCount + ", isActive=" + this.isActive + ")";
        }
    }
}

