package com.ssafy.db.entity;

import java.time.LocalDateTime;

import javax.persistence.Column;
import javax.persistence.Entity;
import javax.persistence.Table;

import lombok.Getter;
import lombok.Setter;

@Entity
@Getter
@Setter
@Table(name = "conference_history")
public class ConferenceHistory extends BaseEntity {
    @Column(name = "conference_id", nullable = false)
    private Long conferenceId;

    @Column(name = "user_id", nullable = false)
    private Long userId;

    @Column(nullable = false)
    private Integer action;

    @Column(name = "inserted_time", nullable = false)
    private LocalDateTime insertedTime;
}
