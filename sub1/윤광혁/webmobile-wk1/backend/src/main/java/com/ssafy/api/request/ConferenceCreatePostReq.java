/*
 * Decompiled with CFR 0.152.
 */
package com.ssafy.api.request;

public class ConferenceCreatePostReq {
    private String title;
    private String description;
    private Long conferenceCategory;

    public String getTitle() {
        return this.title;
    }

    public String getDescription() {
        return this.description;
    }

    public Long getConferenceCategory() {
        return this.conferenceCategory;
    }

    public void setTitle(String title) {
        this.title = title;
    }

    public void setDescription(String description) {
        this.description = description;
    }

    public void setConferenceCategory(Long conferenceCategory) {
        this.conferenceCategory = conferenceCategory;
    }
}

