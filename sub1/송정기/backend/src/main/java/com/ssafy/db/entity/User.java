package com.ssafy.db.entity;

import com.fasterxml.jackson.annotation.JsonIgnore;

import lombok.Getter;
import lombok.Setter;

import javax.persistence.Entity;

/**
 * 유저 모델 정의.
 */
@Entity
@Getter
@Setter
public class User extends BaseEntity{
    @javax.persistence.Column(length = 30)
    String position;
    @javax.persistence.Column(length = 30)
    String department;
    @javax.persistence.Column(nullable = false, length = 30)
    String name;
    @javax.persistence.Column(nullable = false, unique = true, length = 16)
    String userId;

    @JsonIgnore
    @javax.persistence.Column(nullable = false, length = 100)
    String password;
}
