/*
 * Decompiled with CFR 0.152.
 * 
 * Could not load the following classes:
 *  javax.persistence.Column
 *  javax.persistence.Entity
 *  javax.persistence.Table
 */
package com.ssafy.db.entity;

import com.ssafy.db.entity.BaseEntity;
import java.time.LocalDateTime;
import javax.persistence.Column;
import javax.persistence.Entity;
import javax.persistence.Table;

@Entity
@Table(name="conference")
public class Conference
extends BaseEntity {
    @Column(name="owner_id", nullable=false)
    private Long ownerId;
    @Column(name="conference_category", nullable=false)
    private Long conferenceCategory;
    @Column(name="call_start_time")
    private LocalDateTime callStartTime;
    @Column(name="call_end_time")
    private LocalDateTime callEndTime;
    @Column(name="thumbnail_url", length=255)
    private String thumbnailUrl;
    @Column(nullable=false, length=100)
    private String title;
    @Column(nullable=false, length=500)
    private String description;
    @Column(name="is_active", nullable=false)
    private Boolean isActive;

    public Long getOwnerId() {
        return this.ownerId;
    }

    public Long getConferenceCategory() {
        return this.conferenceCategory;
    }

    public LocalDateTime getCallStartTime() {
        return this.callStartTime;
    }

    public LocalDateTime getCallEndTime() {
        return this.callEndTime;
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

    public Boolean getIsActive() {
        return this.isActive;
    }

    public void setOwnerId(Long ownerId) {
        this.ownerId = ownerId;
    }

    public void setConferenceCategory(Long conferenceCategory) {
        this.conferenceCategory = conferenceCategory;
    }

    public void setCallStartTime(LocalDateTime callStartTime) {
        this.callStartTime = callStartTime;
    }

    public void setCallEndTime(LocalDateTime callEndTime) {
        this.callEndTime = callEndTime;
    }

    public void setThumbnailUrl(String thumbnailUrl) {
        this.thumbnailUrl = thumbnailUrl;
    }

    public void setTitle(String title) {
        this.title = title;
    }

    public void setDescription(String description) {
        this.description = description;
    }

    public void setIsActive(Boolean isActive) {
        this.isActive = isActive;
    }
}

